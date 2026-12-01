"""Živý katalog schopností Ady a Noxe (fáze D, Michal 1. 12. 2026).

Čte skutečné nastavení klientů místo inventury z 19. 11.: MCP servery, pluginy a skills.
Z konfigurace se berou JEN názvy, typ, rozsah a zapnutí/vypnutí – nikdy příkazy,
argumenty, URL ani proměnné prostředí (bývají v nich tokeny).

Ověření připojení (`agent-lease catalog-check`) spustí `claude mcp list` (spouští všechny
servery, ~1 min, ~1 GB) a uloží jen název + stav do ~/.agent-lease/catalog-health.json.
Web ho pouští mimo svou cgroup přes `systemd-run`, aby nenarazil na MemoryMax webu.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import tomllib
from pathlib import Path

HEALTH_FILE = "catalog-health.json"
_STATUS = {"✔": "connected", "✓": "connected", "!": "needs_auth", "✘": "failed", "✗": "failed", "-": "not_configured"}
# `jméno: <příkaz nebo URL> - <značka> <text>`; příkaz/URL se zahodí
_LINE = re.compile(r"^(?P<name>[^:]+(?::[^:\s]+:[^:]+)?):\s.*\s-\s(?P<mark>[✔✓!✘✗-])\s")


def _load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _skills(directory: Path) -> list[str]:
    try:
        return sorted(d.name for d in directory.iterdir() if (d / "SKILL.md").is_file())
    except OSError:
        return []


def _short_project(path: str, home: Path) -> str:
    return "~" + path[len(str(home)):] if path.startswith(str(home)) else path


def ada_inventory(home: Path) -> list[dict]:
    items: list[dict] = []
    claude = _load_json(home / ".claude.json")
    for name, cfg in (claude.get("mcpServers") or {}).items():
        items.append({"name": name, "kind": "mcp", "scope": "globálně",
                      "transport": "http" if isinstance(cfg, dict) and cfg.get("url") else "stdio", "enabled": True})
    for project, data in (claude.get("projects") or {}).items():
        for name, cfg in ((data or {}).get("mcpServers") or {}).items():
            items.append({"name": name, "kind": "mcp", "scope": _short_project(project, home),
                          "transport": "http" if isinstance(cfg, dict) and cfg.get("url") else "stdio", "enabled": True})
    settings = _load_json(home / ".claude" / "settings.json")
    installed = (_load_json(home / ".claude" / "plugins" / "installed_plugins.json").get("plugins") or {})
    for key, enabled in (settings.get("enabledPlugins") or {}).items():
        rec = installed.get(key) or []
        version = rec[0].get("version", "") if rec and isinstance(rec[0], dict) else ""
        items.append({"name": key.split("@")[0], "kind": "plugin", "scope": key.split("@")[-1],
                      "version": str(version)[:20], "enabled": bool(enabled)})
    for name in _skills(home / ".claude" / "skills"):
        items.append({"name": name, "kind": "skill", "scope": "globálně", "enabled": True})
    return items


def nox_inventory(home: Path) -> list[dict]:
    items: list[dict] = []
    try:
        cfg = tomllib.loads((home / ".codex" / "config.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    for name, server in (cfg.get("mcp_servers") or {}).items():
        server = server if isinstance(server, dict) else {}
        items.append({"name": name, "kind": "mcp", "scope": "globálně", "transport": "http" if server.get("url") else "stdio",
                      "enabled": server.get("enabled", True) is not False})
    for key, plugin in (cfg.get("plugins") or {}).items():
        plugin = plugin if isinstance(plugin, dict) else {}
        items.append({"name": key.split("@")[0], "kind": "plugin", "scope": key.split("@")[-1],
                      "enabled": plugin.get("enabled", True) is not False})
    for base, scope in ((home / ".codex" / "skills", "globálně"), (home / ".codex" / "skills" / ".system", "systém"),
                        (home / ".agents" / "skills", "globálně")):   # .system = vestavěné skills Codexu (review #66)
        for name in _skills(base):
            items.append({"name": name, "kind": "skill", "scope": scope, "enabled": True})
    return items


def parse_claude_mcp_list(output: str) -> dict[str, str]:
    """Jen název → stav; příkaz, argumenty a URL z výstupu se nikam neukládají."""
    health = {}
    for line in output.splitlines():
        m = _LINE.match(line.strip())
        if m:
            health[m.group("name").strip()[:120]] = _STATUS[m.group("mark")]
    return health


def run_health_check(state_dir: Path, *, timeout: int = 240) -> dict:
    """`agent-lease catalog-check`: ověří připojení MCP Ady a výsledek uloží (0600, atomicky)."""
    started = time.time()
    try:
        claude = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude")   # systemd PATH ho nemá
        run = subprocess.run([claude, "mcp", "list"], capture_output=True, text=True, timeout=timeout,
                             cwd=str(Path.home()), check=False)
        result = {"at": started, "took": round(time.time() - started, 1), "ada": parse_claude_mcp_list(run.stdout)}
        if run.returncode != 0:   # review #66: jen kód, ne surový stderr (může obsahovat cesty/URL)
            result = {**result, "ada": {}, "error": f"exit {run.returncode}"}
    except (OSError, subprocess.TimeoutExpired) as exc:
        result = {"at": started, "took": round(time.time() - started, 1), "ada": {}, "error": type(exc).__name__}
    path = state_dir / HEALTH_FILE
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False)
    os.replace(tmp, path)
    return result


def catalog_report(state_dir: Path, home: Path | None = None) -> dict:
    home = home or Path.home()
    health = _load_json(state_dir / HEALTH_FILE)
    return {"agents": {"ada": ada_inventory(home), "nox": nox_inventory(home)},
            "health": {"at": health.get("at"), "took": health.get("took"), "error": health.get("error"),
                       "ada": health.get("ada") or {}}}
