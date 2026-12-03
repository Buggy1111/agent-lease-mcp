"""Pozná headless běh mostu, který smí jen svůj úkol (2. 12. 2026: běh #2594 převzal #2596–#2604).

Most dá příkazu AGENT_LEASE_BRIDGE_TASK. Hooky ho dědí přímo; MCP server stdio ho od Codexu
nedostane (Codex předává serverům jen vyjmenované proměnné), proto se hledá i u předků
v /proc. Pojistka správnosti, ne bezpečnostní hranice: jen omezuje, nic nepovoluje.
"""

from __future__ import annotations

import json
import os
import stat
import tempfile
from pathlib import Path

ENV = "AGENT_LEASE_BRIDGE_TASK"
CHECKPOINT_ENV = "AGENT_LEASE_CHECKPOINT_FILE"
BRIDGE_SESSION_PREFIX = "bridge-run-"


def bridge_run_session(task: int) -> str:
    """Session nájmů, které si vezme headless běh úkolu; most je po potvrzeném konci běhu vrátí."""
    return f"{BRIDGE_SESSION_PREFIX}{int(task)}"
CHECKPOINT_NAME = "checkpoint.json"
CHECKPOINT_DIR_PREFIX = "agent-lease-cp-"


def _scope_env(max_depth: int = 8) -> dict[str, str]:
    """Proměnné mostu z vlastního prostředí, nebo z nejbližšího předka, který marker má (obě z téhož)."""
    if os.environ.get(ENV):
        return {k: os.environ.get(k, "") for k in (ENV, CHECKPOINT_ENV)}
    pid = os.getppid()
    for _ in range(max_depth):
        if pid <= 1:
            break
        try:
            items = Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
            env = dict(item.decode(errors="replace").split("=", 1) for item in items if b"=" in item)
            if env.get(ENV):
                return {k: env.get(k, "") for k in (ENV, CHECKPOINT_ENV)}
            pid = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
    return {}


def bridge_task(max_depth: int = 8) -> str:
    """Číslo úkolu, pro který běží tento (nebo nadřazený) headless běh; jinak ""."""
    value = _scope_env(max_depth).get(ENV, "")
    return value if value.isdigit() else ""


def checkpoint_file() -> Path | None:
    """Soubor, kterým headless běh předá checkpoint mostu (most ho uloží svým tokenem); jen ověřené místo."""
    raw = _scope_env().get(CHECKPOINT_ENV, "")
    path = Path(raw)
    parent = path.parent
    try:
        ok = (path.is_absolute() and path.name == CHECKPOINT_NAME and parent.name.startswith(CHECKPOINT_DIR_PREFIX)
              and parent.parent == Path(tempfile.gettempdir()) and not parent.is_symlink()
              and parent.stat().st_uid == os.getuid())
    except OSError:
        ok = False
    return path if ok else None


MAX_CHECKPOINT_BYTES = 16_384


def handoff_checkpoint(message_id: int, step_done: str, next_step: str = "", evidence: str = "") -> bool:
    """Headless běh zapíše checkpoint svého úkolu do souboru mostu (atomicky, bez symlinků)."""
    path = checkpoint_file()
    if path is None or bridge_task() != str(message_id) or not step_done.strip():
        return False
    # otisk pracovní kopie (git_head, dirty) sem nepatří: spočítá ho most sám (A6, security review)
    data = json.dumps({"step_done": step_done, "next_step": next_step, "evidence": evidence},
                      ensure_ascii=False).encode()
    if len(data) > MAX_CHECKPOINT_BYTES:
        return False
    tmp = path.with_name(f".{path.name}.{os.getpid()}")
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except OSError:
        tmp.unlink(missing_ok=True)
        return False
    return True


def read_handoff(path: Path, seen: list) -> dict | None:
    """Most: nový checkpoint ze souboru, jinak None. Otevře se jednou (bez symlinku, neblokující) a vše
    se ověří na deskriptoru: obyčejný soubor, vlastník, velikost, nejvýš MAX bajtů (review #82)."""
    try:
        dfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
        finally:
            os.close(dfd)
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_size > MAX_CHECKPOINT_BYTES
                or (st.st_mtime_ns, st.st_ino) == seen[0]):
            return None
        chunks, size = [], 0
        while size <= MAX_CHECKPOINT_BYTES:
            chunk = os.read(fd, MAX_CHECKPOINT_BYTES + 1 - size)
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
        if size > MAX_CHECKPOINT_BYTES:
            return None
        seen[0] = (st.st_mtime_ns, st.st_ino)
        data = json.loads(b"".join(chunks))
    except (OSError, ValueError):
        return None
    finally:
        os.close(fd)
    fields = ("step_done", "next_step", "evidence")
    if not isinstance(data, dict) or not all(isinstance(data.get(k, ""), str) for k in fields):
        return None
    return {k: data.get(k, "") for k in fields}
