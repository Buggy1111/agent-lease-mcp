"""Headless client commands, process supervision and output parsing.

Runtime supervision hooks resolve through bridge to preserve existing patch points.
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
import select
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import weakref
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import bridge_scope, workspace
from .cgroup import CgroupWatchdog, CommandCgroup

# `{prompt}` se nahradí jedním argumentem (bez shellu → žádná injekce přes text zprávy).
DEFAULT_COMMANDS = {
    # `{last_message}`: Codex zapíše jen svou finální odpověď do souboru. Bez toho
    # by výsledek byl celý přepis běhu (výpisy nástrojů, hooky, tokeny) oříznutý
    # na konec — odpověď zahrabaná v šumu (živý test 20. 10., task #288).
    # C3a: `--json` / `--output-format json` hlásí spotřebu tokenů a skutečný model.
    "codex": "codex exec --sandbox read-only --skip-git-repo-check --json "
             "--output-last-message {last_message} {prompt}",
    "claude-code": "claude -p {prompt} --output-format json --permission-mode plan",
}
# Kam vložit připnutý model (C3a). Bez něj běží výchozí model účtu, který se mění
# s nastavením člověka (11. 11. přepnutí na jiný model změnilo i bezobslužné běhy).
_MODEL_FLAG = {"codex": "-m", "claude-code": "--model"}
_RATE_LIMIT = re.compile(
    r"rate.?limit|usage limit|weekly limit|too many requests|\b429\b|quota", re.IGNORECASE,
)
_RESET = re.compile(r"(?:in|after)\s+(\d+)\s*(second|sec|s|minute|min|m|hour|h)", re.IGNORECASE)
_CALENDAR_RESET = re.compile(
    r"\bresets\s+([A-Z][a-z]{2})\s+(\d{1,2}),\s*(\d{1,2})"
    r"(?::(\d{2}))?\s*(am|pm)\s*\(([^)]+)\)", re.IGNORECASE,
)
_MONTHS = {name: number for number, name in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"),
    1,
)}


@dataclass
class RunResult:
    ok: bool
    output: str
    rate_limited: bool = False
    retry_after: float | None = None
    # Běh zastaven, protože worker přišel o lease (vypršel, zrušen): výsledek
    # se nesmí ohlásit ani potvrdit (Nox, audit #535 bod 2b/2d).
    aborted: bool = False
    # Ukončení skupiny procesů se nepodařilo potvrdit → nikdy nehlásit „hotovo“.
    cleanup_failed: bool = False
    # C3a: spotřeba, jak ji hlásí klient; None = klient nic strojově čitelného nevrátil.
    usage: dict | None = None
    # Only a normally completed command has an exit status: setup/timeout is not a failing test.
    returncode: int | None = None


def parse_retry_after(text: str, *, now: float | None = None) -> float | None:
    m = _RESET.search(text)
    if m:
        n = int(m.group(1))
        unit = m.group(2).lower()
        return n * (3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1)
    calendar = _CALENDAR_RESET.search(text)
    if not calendar:
        return None
    month_name, day, hour, minute, meridiem, zone_name = calendar.groups()
    try:
        zone = ZoneInfo(zone_name)
        current = datetime.fromtimestamp(time.time() if now is None else now, zone)
        hour_value = int(hour) % 12 + (12 if meridiem.lower() == "pm" else 0)
        candidate = datetime(
            current.year, _MONTHS[month_name.lower()], int(day), hour_value,
            int(minute or 0), tzinfo=zone,
        )
        if candidate <= current:
            candidate = candidate.replace(year=current.year + 1)
    except (KeyError, ValueError, ZoneInfoNotFoundError):
        return None
    return candidate.timestamp() - current.timestamp()


def run_command(template: str, prompt: str, *, timeout: float, on_tick=None,
                gate=None, can_launch=None, use_cgroup: bool = False,
                on_cgroup_created=None, idle_timeout: float | None = None,
                progress=None, wrap=None, tail: int = 4000, activity=None,
                extra_env: dict | None = None) -> RunResult:
    """
    `extra_env` = proměnné navíc pro spouštěný příkaz (AGENT_LEASE_BRIDGE_TASK: běh smí jen svůj úkol).
    `activity` = sdílený seznam [monotonic čas posledního postupu] pro hlášení stavu (TODO 5).
    `tail` = kolik konce výstupu vrátit (sonda D3 potřebuje celý proud událostí).
    `timeout` je absolutní strop běhu. S `idle_timeout` (B5) se běh ukončí i dřív,
    když tak dlouho nevykázal žádný postup: výstup, `progress()` (např. nový
    checkpoint) nebo spotřebu CPU v delegované cgroup.
    """
    from . import bridge as _bridge

    with tempfile.TemporaryDirectory(prefix="agent-lease-run-") as tmp:
        last = os.path.join(tmp, "last-message.txt")
        try:
            group = _bridge.CommandCgroup() if use_cgroup else None
        except (OSError, ValueError) as exc:
            return RunResult(False, f"cannot create delegated command cgroup: {exc}")
        watchdog = None
        try:
            if group is not None and on_cgroup_created is not None:
                on_cgroup_created(group)
            if group is not None:
                watchdog = _bridge.CgroupWatchdog(group)
            result = _bridge._run(template, prompt, last, timeout=timeout, on_tick=on_tick,
                          gate=gate, can_launch=can_launch, group=group, watchdog=watchdog,
                          idle_timeout=idle_timeout, progress=progress, wrap=wrap, tail=tail,
                          activity=activity, extra_env=extra_env)
        except BaseException:
            try:
                if watchdog is not None:
                    watchdog.finish(clean=False)
            finally:
                if group is not None:
                    group.cleanup()
            raise
        if group is not None:
            try:
                clean = group.cleanup()
            except BaseException:
                watchdog.finish(clean=False)
                raise
            watchdog_ok = watchdog.finish(clean=clean)
            if not clean or not watchdog_ok:
                result = dataclasses.replace(result, ok=False, cleanup_failed=True)
        if result.ok and "{last_message}" in template:
            try:
                final = Path(last).read_text(encoding="utf-8").strip()
            except OSError:
                final = ""
            if final:
                # zachovat cleanup_failed a ostatní příznaky (Nox #555/1)
                return dataclasses.replace(result, output=clip_answer(final))
        return result


# B5: kolik CPU za jedno okno vzorkování znamená, že příkaz pořád pracuje.
PROGRESS_SAMPLE_SECONDS = 30.0
PROGRESS_CPU_USEC = 1_000_000


def _cgroup_cpu_usec(group: CommandCgroup | None) -> int | None:
    if group is None:
        return None
    try:
        for line in (group.path / "cpu.stat").read_text().splitlines():
            key, _, value = line.partition(" ")
            if key == "usage_usec":
                return int(value)
    except (OSError, ValueError):
        return None
    return None


def _run(template: str, prompt: str, last: str, *, timeout: float, on_tick=None,
         gate=None, can_launch=None, group: CommandCgroup | None = None,
         watchdog: CgroupWatchdog | None = None, idle_timeout: float | None = None,
         progress=None, wrap=None, tail: int = 4000, activity=None,
         extra_env: dict | None = None) -> RunResult:
    from . import bridge as _bridge

    argv = [prompt if part == "{prompt}" else last if part == "{last_message}" else part
            for part in shlex.split(template)]
    if wrap is not None:  # C1b: zápisový běh opravy v bwrap (adresář s odpovědí CLI zůstane zapisovatelný)
        argv = wrap(argv, os.path.dirname(last))
    if _bridge._PRCTL is None:
        return RunResult(False, "cannot start: Linux parent-death supervision unavailable")
    proc = None
    try:
        # Vlastní skupina procesů: ukončuje se celá, i s potomky (`codex exec` spouští
        # další procesy). Dřív timeout zabil jen přímý proces (audit #535 bod 1).
        parent_pid = os.getpid()
        with gate() if gate else nullcontext():
            if watchdog and watchdog.failed():
                return RunResult(False, "cgroup watchdog stopped before launch", cleanup_failed=True)
            if can_launch and not can_launch():
                return RunResult(False, "stopped before launch: task paused or lease lost",
                                 aborted=True)
            read_fd, write_fd = os.pipe()
            guard_args = ([f"--cgroup-kill-fd={group.guard_kill_fd}"] if group else [])
            pass_fds = (write_fd, group.procs_fd, group.guard_kill_fd) if group else (write_fd,)

            def setup_child() -> None:
                _die_with_parent(parent_pid)
                if group is not None:
                    try:
                        if os.write(group.procs_fd, b"0") != 1:
                            os._exit(127)
                    except OSError:
                        os._exit(127)

            try:
                proc = subprocess.Popen(
                    [sys.executable, "-m", "agent_lease_mcp.process_guard",
                     f"--ready-fd={write_fd}", *guard_args, *argv],
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, start_new_session=True, pass_fds=pass_fds,
                    env={**os.environ, **extra_env} if extra_env else None,
                    preexec_fn=setup_child,  # noqa: PLW1509
                )
            except BaseException:
                os.close(read_fd)
                raise
            finally:
                os.close(write_fd)
            try:
                try:
                    readable, _, _ = select.select([read_fd], [], [], 10)
                    ready = bool(readable and os.read(read_fd, 1) == b"1")
                except OSError as exc:
                    gone = _bridge._kill_group(proc)
                    return RunResult(False, f"cannot confirm command launch: {exc}",
                                     cleanup_failed=not gone)
                except BaseException:
                    _bridge._kill_group(proc)
                    raise
            finally:
                os.close(read_fd)
            if not ready:
                gone = _bridge._kill_group(proc)
                return RunResult(False, "cannot confirm command launch", cleanup_failed=not gone)
    except OSError as exc:
        gone = _bridge._kill_group(proc) if proc is not None else True
        return RunResult(False, f"cannot start {argv[0] if argv else '<empty command>'}: {exc}",
                         cleanup_failed=not gone)
    started = time.monotonic()
    chunks: list[bytes] = []
    reported = activity is not None   # most z toho hlásí stav běhu (TODO 5)
    activity = activity if reported else []   # poslední doložený postup (B5)
    activity[:] = [started]

    def read_output() -> None:
        # Po kouscích, ať je vidět, že příkaz pořád něco dělá; konec = EOF všech zapisovatelů.
        fd = proc.stdout.fileno() if proc.stdout else None
        while fd is not None:
            try:
                data = os.read(fd, 65536)
            except OSError:
                break
            if not data:
                break
            chunks.append(data)
            activity[0] = time.monotonic()

    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()
    sampled_at, cpu_seen = started, _bridge._cgroup_cpu_usec(group)
    # Vzorkovat aspoň 3× za limit nečinnosti, jinak by krátký limit uplynul dřív než první
    # vzorek postupu (Nox #4). CPU práh se úměrně zmenší (1 s CPU za 30 s).
    sample_every = (min(_bridge.PROGRESS_SAMPLE_SECONDS, max(0.05, idle_timeout / 3))
                    if idle_timeout is not None else _bridge.PROGRESS_SAMPLE_SECONDS)
    cpu_needed = _bridge.PROGRESS_CPU_USEC * sample_every / _bridge.PROGRESS_SAMPLE_SECONDS
    tick_error = None
    try:
        while proc.poll() is None:
            if watchdog and watchdog.failed():
                _bridge._kill_group(proc)
                reader.join(2)
                return RunResult(False, "cgroup watchdog stopped during command",
                                 aborted=True, cleanup_failed=True)
            now = time.monotonic()
            if now - started > timeout:
                gone = _bridge._kill_group(proc)
                reader.join(2)
                return RunResult(False, f"timed out after {int(timeout)} s",
                                 cleanup_failed=not gone or reader.is_alive())
            # vzorkovat i bez limitu nečinnosti, když se postup hlásí (TODO 5)
            if (idle_timeout is not None or reported) and now - sampled_at >= sample_every:
                sampled_at = now
                cpu_now = _bridge._cgroup_cpu_usec(group)
                if cpu_now is not None and cpu_seen is not None and cpu_now - cpu_seen >= cpu_needed:
                    activity[0] = now
                cpu_seen = cpu_now if cpu_now is not None else cpu_seen
                if progress is not None and progress():
                    activity[0] = now
            if idle_timeout is not None and now - activity[0] > idle_timeout:
                gone = _bridge._kill_group(proc)
                reader.join(2)
                return RunResult(False, f"stalled: no progress for {int(idle_timeout)} s "
                                 f"(output, checkpoint or CPU) after {int(now - started)} s",
                                 cleanup_failed=not gone or reader.is_alive())
            # on_tick vrátí False = worker přišel o lease → okamžitě zastavit.
            if on_tick and on_tick() is False:
                gone = _bridge._kill_group(proc)
                reader.join(2)
                return RunResult(False, "stopped: the task lease was lost or cancelled",
                                 aborted=True, cleanup_failed=not gone or reader.is_alive())
            time.sleep(0.2)
    except Exception as exc:  # noqa: BLE001 — preserve cleanup failure before propagating
        tick_error = exc
    finally:
        # Výjimka (třeba výpadek brokeru v on_tick) nesmí nechat proces běžet,
        # zatímco bridge začne další kolo (audit #535 bod 1). Uklidí i potomky
        # i po normálním konci vedoucího procesu (#550/3).
        gone = _bridge._kill_group(proc)
    reader.join(5)
    if reader.is_alive():
        # A descendant may still hold the output pipe after the leader exited,
        # including one that escaped our process group. Never report success.
        return RunResult(False, "could not verify that all command output streams closed",
                         aborted=tick_error is not None, cleanup_failed=True)
    if tick_error is not None:
        if not gone:
            return RunResult(False, "cannot confirm process cleanup after a worker error",
                             aborted=True, cleanup_failed=True)
        raise tick_error
    output = b"".join(chunks).decode("utf-8", errors="replace").strip()
    output, usage = extract_usage(template, output)  # z celého výstupu, před oříznutím
    if proc.returncode != 0 and _RATE_LIMIT.search(output):
        return RunResult(False, output[-1500:], True, parse_retry_after(output),
                         cleanup_failed=not gone, usage=usage, returncode=proc.returncode)
    answer = proc.returncode == 0 and bool(usage) and usage.get("source") == "claude-json"
    return RunResult(proc.returncode == 0, clip_answer(output) if answer else output[-tail:],
                     cleanup_failed=not gone, usage=usage, returncode=proc.returncode)


ANSWER_CHARS = 12_000   # hotová odpověď agenta; pod MAX_TEXT_CHARS (20 000) i s hlavičkou výsledku


def clip_answer(text: str, limit: int = ANSWER_CHARS) -> str:
    """Odpověď se čte od začátku: delší zkrátit na začátek s poznámkou (2. 12.: konec-4000 ztratil půlku posudku)."""
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + f"\n\n[… zkráceno: odpověď měla {len(text)} znaků, zobrazeno prvních {limit}]"


BRIDGE_TASK_ENV = bridge_scope.ENV


def bridge_task_env(mid: int) -> dict:
    """Headless běh mostu nese číslo svého úkolu: hook a MCP mu nedovolí převzít cizí (2. 12.: #2596–#2604)."""
    return {BRIDGE_TASK_ENV: str(mid)}


class CheckpointHandoff:
    """Soubor, kterým headless běh předá checkpoint (MCP `checkpoint` bez tokenu); most ho uloží svým tokenem."""

    def __init__(self) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix=bridge_scope.CHECKPOINT_DIR_PREFIX))
        self.path = self.dir / bridge_scope.CHECKPOINT_NAME
        self._seen: list = [None]
        weakref.finalize(self, shutil.rmtree, str(self.dir), True)

    def env(self) -> dict:
        return {bridge_scope.CHECKPOINT_ENV: str(self.path)}

    def ingest(self, store, mid: int, agent: str, token: str) -> bool:
        """Nový checkpoint ze souboru uloží do místnosti; chyba nikdy nezastaví běh."""
        cp = bridge_scope.read_handoff(self.path, self._seen)
        if cp is None:
            return False
        try:
            head, dirty = workspace.workspace_state(os.getcwd())   # otisk počítá most, ne běh (A6)
            return store.checkpoint(mid, agent, token, cp["step_done"], cp["next_step"],
                                    head, dirty, cp["evidence"])
        except Exception:  # noqa: BLE001 — vadný checkpoint agenta nesmí shodit dohled
            return False


def run_status(agent: str, mid: int, began: float, activity: list, now: float) -> str:
    """Stav mostu během úkolu (TODO 5): web ho čte jako průběžné hlášení. Jen čísla, žádný výstup příkazu."""
    status = f"bridge: {agent} task #{mid}, running {int(now - began)} s"
    return status + (f", last activity {max(0, int(now - activity[0]))} s ago" if activity else "")


def with_model(agent: str, command: str, model: str) -> str:
    """Příkaz s připnutým modelem (C3a); bez modelu nebo u neznámého klienta beze změny."""
    if not model or agent not in _MODEL_FLAG or " {prompt}" not in command:
        return command
    return command.replace(" {prompt}", f" {_MODEL_FLAG[agent]} {shlex.quote(model)} {{prompt}}", 1)


def _int(value) -> int | None:
    return value if type(value) is int and value >= 0 else None


def extract_usage(template: str, output: str) -> tuple[str, dict | None]:
    """
    Text výsledku a spotřeba ze strojového výstupu klienta (C3a).

    Claude `--output-format json`: jeden objekt s `result`, `usage`, `modelUsage`
    a `total_cost_usd`. Codex `--json`: řádky událostí; spotřebu nese událost s
    `usage` (bere se poslední). Cokoli jiného: text beze změny, spotřeba None
    („neznámo“, nikdy nula).
    """
    if "--output-format json" in template:
        try:
            data = json.loads(output)
        except ValueError:
            return output, None
        if not isinstance(data, dict):
            return output, None
        raw = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        models = data.get("modelUsage") if isinstance(data.get("modelUsage"), dict) else {}
        text = data.get("result") if isinstance(data.get("result"), str) else output
        cost = data.get("total_cost_usd")
        return text, {
            "source": "claude-json", "model": ",".join(sorted(models)) or None,
            "input_tokens": _int(raw.get("input_tokens")),
            "output_tokens": _int(raw.get("output_tokens")),
            "cache_read_tokens": _int(raw.get("cache_read_input_tokens")),
            "cache_creation_tokens": _int(raw.get("cache_creation_input_tokens")),
            "cost_usd": cost if isinstance(cost, (int, float)) and cost >= 0 else None,
        }
    if " --json" in template:
        usage = None
        for line in output.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict) and isinstance(event.get("usage"), dict):
                raw = event["usage"]
                total, cached = _int(raw.get("input_tokens")), _int(raw.get("cached_input_tokens"))
                # Codex počítá cache do input_tokens (Claude zvlášť); sjednotit, ať se
                # v součtech C3b nepočítá dvakrát (C0 Noxe 12. 11.).
                fresh = total - cached if total is not None and cached is not None\
                    and cached <= total else total
                usage = {"source": "codex-jsonl", "model": None,
                         "input_tokens": fresh,
                         "output_tokens": _int(raw.get("output_tokens")),
                         "cache_read_tokens": _int(raw.get("cached_input_tokens")),
                         "cache_creation_tokens": None, "cost_usd": None}
        return output, usage
    return output, None


def _resolve_prctl():
    try:
        import ctypes
        return ctypes.CDLL("libc.so.6", use_errno=True).prctl
    except (OSError, AttributeError):
        return None


# Vyřešit v rodiči: v potomkovi po fork() se nesmí nic importovat (zámky jiných vláken).
_PRCTL = _resolve_prctl()


def _die_with_parent(parent_pid: int) -> None:
    """
    Linux: dohled dostane SIGTERM, když bridge zemře. Před spuštěním příkazu si
    nastaví obsluhu, která zabije celou skupinu; před nastavením obsluhy zemře
    bez spuštění příkazu. Procesy, které skupinu opustí, tím nejsou chráněné.
    """
    # Called after fork: use the already loaded facade without importing or taking import locks.
    _bridge = sys.modules[__package__ + ".bridge"]

    if _bridge._PRCTL is not None and (_bridge._PRCTL(1, int(signal.SIGTERM)) != 0
                               or os.getppid() != parent_pid):
        os._exit(127)  # cannot establish protection or parent already died


def _kill_group(proc: subprocess.Popen, grace: float = 3.0) -> bool:
    """
    Ukončí CELOU skupinu procesu: SIGTERM, po `grace` s SIGKILL. Skupina = PID
    vedoucího (start_new_session), uložené hned při startu — ne `getpgid` podle
    už skončeného vedoucího, jinak by potomci, kteří ho přežili, unikli (Nox #540/1).
    Vrací True, když skupina prokazatelně zanikla.
    """
    pgid = proc.pid
    deadline = time.monotonic() + grace
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pgid, sig)
        except ProcessLookupError:
            break                       # skupina už neexistuje
        except PermissionError:
            return False
        while time.monotonic() < deadline:
            try:
                proc.wait(timeout=0.1)  # reapne vedoucího, ať nevisí jako zombie
            except subprocess.TimeoutExpired:
                pass
            try:
                os.killpg(pgid, 0)
            except ProcessLookupError:
                return True
            except PermissionError:
                return False
            time.sleep(0.05)
        deadline = time.monotonic() + 2.0
    try:
        proc.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        return False
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    return False


OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


def run_openrouter(prompt: str, *, model: str, api_key: str, base_url: str = OPENROUTER_URL,
                   timeout: float = 600) -> RunResult:
    """
    Úkol pro libovolný model přes OpenRouter (jeden klíč, stovky modelů).

    Je to čistý textový dotaz bez nástrojů — model nemá přístup k souborům ani
    shellu, takže je z podstaty read-only. Hodí se na review, plán, rešerši,
    druhý názor. Klíč jde jen z prostředí a nikdy se neloguje.
    """
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(
        base_url, data=body, method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                 "X-Title": "agent-lease"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as exc:
        if exc.code in (402, 429):
            wait = exc.headers.get("Retry-After")
            return RunResult(False, f"OpenRouter HTTP {exc.code}", True,
                             float(wait) if wait and wait.isdigit() else 900.0)
        return RunResult(False, f"OpenRouter HTTP {exc.code}")
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return RunResult(False, f"OpenRouter unavailable: {exc}")
    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return RunResult(False, f"OpenRouter: unexpected response: {str(data)[:300]}")
    return RunResult(True, clip_answer(str(text).strip()))
