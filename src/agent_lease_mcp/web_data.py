"""Data pro web: projekty, spotřeba, paměť agentů, otevřené úkoly (vyděleno z webui.py, max 800 řádků)."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from ._store_common import _FROM_MSG, _JOIN_RECEIPTS, _MSG_COLS, _RECEIPT_COLS, _row_to_message
from .config import Settings, human_name
from .hygiene import heuristic_risk
from .memory_stale import missing_paths
from .store import Store
from .web_session import SESSION_MAX_AGE_SECONDS

# Šum v historii: stav poskytovatele se zapisuje každou minutu (desítky tisíc řádků).
HISTORY_NOISE = ("provider-state",)
_PROJECT_CACHE: dict[str, str] = {}


def project_of(repo: str) -> str:
    """Název projektu pro repo/worktree: pracovní kopie patří pod svůj hlavní repozitář."""
    if repo in _PROJECT_CACHE:
        return _PROJECT_CACHE[repo]
    path, name = Path(repo), Path(repo).name or repo
    try:
        common = subprocess.run(["git", "-C", repo, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, text=True, timeout=3, check=True).stdout.strip()
        name = Path(common).parent.name if common.endswith("/.git") else name
    except (OSError, subprocess.SubprocessError):
        # Smazané/přesunuté pracovní kopie Agent Lease (dev/work/agent-lease-*, nox-*) patří pod hlavní repo.
        parts = path.parts
        if "work" in parts and parts.index("work") + 1 < len(parts):
            first = parts[parts.index("work") + 1]
            name = "agent-lease-mcp" if first.startswith(("agent-lease", "nox-")) else first
        elif ".claude" in parts:
            name = parts[parts.index(".claude") - 1]
    _PROJECT_CACHE[repo] = name
    return name


def about_report(store: Store, settings: Settings, port: int) -> dict:
    """Nastavení → O systému: co běží a kde (bez tajemství)."""
    from importlib.metadata import PackageNotFoundError, version
    try:
        pkg = version("agent-lease-mcp")
    except PackageNotFoundError:
        pkg = "neznámá"
    with store._connect() as con:
        journal = con.execute("PRAGMA journal_mode").fetchone()[0]
        messages = con.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
    runtime = Path(sys.prefix).resolve().parent.name
    return {"version": pkg, "runtime": runtime if runtime.startswith("runtime-") else "vývojové prostředí",
            "address": f"http://localhost:{port}", "db": str(settings.db_path), "journal": journal,
            "messages": messages, "session_days": SESSION_MAX_AGE_SECONDS // 86400, "python": sys.version.split()[0]}


def db_version(path: Path) -> int:
    try:
        st = os.stat(path)
    except OSError:
        return 0
    return st.st_mtime_ns ^ st.st_size


MEMORY_MAX_CHARS = 64_000   # jedna poznámka; delší se ořízne (web je náhled, ne editor)


def _memory_files(home: Path) -> list[tuple[str, Path]]:
    """Skutečná paměť agentů: poznámky Ady (Claude Code auto-memory) a Noxova AGENTS.md. Bez symlinků."""
    files = [("ada", f) for f in sorted((home / ".claude" / "projects").glob("*/memory/*.md")) if f.name != "MEMORY.md"]
    files.append(("nox", home / ".codex" / "AGENTS.md"))
    return [(agent, f) for agent, f in files if f.is_file() and _no_symlink_below(home, f)]


def _no_symlink_below(home: Path, f: Path) -> bool:
    """Review #64: žádná část cesty pod home (.claude, projects, projekt, memory, soubor; .codex) není symlink."""
    rel = f.relative_to(home)
    return not any((home / part).is_symlink() for part in [rel, *list(rel.parents)[:-1]])


def _stat(f: Path):
    try:
        return f.stat()
    except OSError:   # soubor zmizel mezi výpisem a čtením (review #64): přeskočit, ne shodit stream
        return None


def _front_matter(text: str) -> tuple[dict, str]:
    if not text.startswith("---\n") or "\n---" not in text[4:]:
        return {}, text
    head, body = text[4:].split("\n---", 1)
    meta = {}
    for line in head.splitlines():
        key, sep, value = line.strip().partition(":")
        if sep and value.strip() and key in ("name", "description", "type"):
            value = value.strip()
            if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":   # YAML uvozovky kolem hodnoty
                value = value[1:-1].replace('\\"', '"')
            meta[key] = value
    return meta, body.lstrip("-").lstrip("\n")


def memory_version(home: Path | None = None) -> str:
    """Levná změna paměti (počet, nejnovější čas, velikost) pro živé obnovení stránky."""
    stats = [st for _, f in _memory_files(home or Path.home()) if (st := _stat(f))]
    return f"{len(stats)}:{max((s.st_mtime_ns for s in stats), default=0)}:{sum(s.st_size for s in stats)}"


def memory_report(home: Path | None = None) -> dict:
    """Paměť Ady a Noxe pro web (jen čtení, jen přihlášený člověk)."""
    home = home or Path.home()
    out: dict[str, list] = {"ada": [], "nox": []}
    for agent, f in _memory_files(home):
        try:
            text, mtime = f.read_text(encoding="utf-8", errors="replace")[:MEMORY_MAX_CHARS], f.stat().st_mtime
        except OSError:
            continue
        meta, body = _front_matter(text)
        project = f.parent.parent.name if agent == "ada" else ""
        out[agent].append({"id": f"{agent}:{project}/{f.stem}", "slug": f.stem, "name": meta.get("name") or f.stem,
                           "description": meta.get("description", ""), "type": meta.get("type") or "none",
                           "project": project.replace("-", "/").replace("/home/" + home.name, "~") if project else "",
                           "updated_at": mtime, "body": body.strip(),
                           "missing": missing_paths(body, home)})   # report zastaralé paměti (jen čtení)
    out["version"] = memory_version(home)
    return out


OPEN_JOB_STATES = ("pending", "leased", "started", "failed", "needs_review", "dead_letter")


def quarantine_messages(store: Store, messages: list[dict]) -> list[dict]:
    """Human-only display metadata; no external screening or changes to delivery state."""
    trusted = (human_name(store.db_path), "broker")
    with store._connect() as con:
        screens = {r["message_id"]: r["risk"] for r in con.execute(
            "SELECT message_id,risk FROM screens WHERE message_id IN ("
            + ",".join("?" for _ in messages) + ")", [m["id"] for m in messages])}
        for m in messages:
            m["quarantine"] = None
            risk = (0.0 if m["agent"] in trusted else
                    max(heuristic_risk(m["text"]), screens.get(m["id"], 0.0)))
            if risk < store.QUARANTINE_RISK:
                continue
            held = (bool(store._quarantined(con, m["id"], m["recipient"],
                                           next_attempt=m["state"] not in ("leased", "started")))
                    if m["kind"] == "task" else
                    not store.quarantine_approved(m["id"], m["recipient"], m["text"]))
            m["quarantine"] = {"risk": risk, "held": held, "can_approve": bool(held and (
                (m["kind"] == "chat" and m["state"] == "pending") or
                (m["kind"] == "task" and m["state"] == "needs_review"
                 and (m["last_error"] or "").startswith("quarantine"))))}
    return messages


def quarantine_report(store: Store, limit: int = 200) -> dict:
    """Find held pending chats and tasks even outside the room's latest 200 messages."""
    with store._connect() as con:
        rows = con.execute(
            f"SELECT {_MSG_COLS}, {_RECEIPT_COLS} {_FROM_MSG} {_JOIN_RECEIPTS} "
            "WHERE d.state IN ('pending','needs_review') ORDER BY m.id DESC").fetchall()
    messages = [m for m in quarantine_messages(store, [_row_to_message(r, time.time()) for r in rows])
                if m["quarantine"] and m["quarantine"]["held"]]
    return {"messages": messages[:limit], "total": len(messages)}


def open_jobs(store: Store, limit: int = 300) -> list[dict]:
    """Provoz: úkoly na pozadí, které běží, čekají nebo potřebují zásah (zrušit / znovu / schválit)."""
    active = ("pending", "leased", "started")   # zvlášť, ať je stovky starých chyb nevytlačí z limitu
    return (store.open_tasks(active, limit=500)
            + store.open_tasks([s for s in OPEN_JOB_STATES if s not in active], limit=limit))


def usage_report(store: Store, settings: Settings) -> dict:
    """Spotřeba tokenů pro web: 24 h a 7 dní po agentech, stropy z nastavení, poslední běhy."""
    now = time.time()
    agents = {}
    for agent in ("claude-code", "codex"):
        agents[agent] = {"day": store.usage_summary(since=now - 86400, recipient=agent),
                         "week": store.usage_summary(since=now - 7 * 86400, recipient=agent),
                         "last_at": store.usage_summary(recipient=agent)["last_at"]}
    return {"agents": agents, "recent": store.usage_recent(limit=30),
            "caps": {"daily_tokens": settings.daily_budget_tokens, "daily_usd": settings.daily_budget_usd,
                     "task_tokens": settings.task_budget_tokens, "task_usd": settings.task_budget_usd}}



def coordinator_report(store: Store, limit: int = 10) -> list[dict]:
    """Provoz: plány koordinátoru a stav kroků, jen čtení (inspekce nic nespouští)."""
    with store._connect() as con:
        rows = con.execute("SELECT id, owner FROM coord_plans ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    plans = []
    for row in rows:
        try:
            data = store.coordinator_inspect(row["id"], viewer=row["owner"])
        except (KeyError, PermissionError, ValueError):
            continue
        steps = [{**r, "agent": s["agent"], "reviewer": s["reviewer"], "text": s["text"].split("\n")[0][:160],
                  "task_id": b["task_id"], "review_id": b["review_id"], "run_id": b["run_id"]}
                 for r, s, b in zip(data["steps"], data["plan"]["steps"], data["bindings"], strict=True)]
        plans.append({"id": data["id"], "state": data["state"], "evidence_status": data["evidence_status"],
                      "repo": data["plan"]["repo"], "created_at": data["created_at"], "steps": steps})
    return plans

