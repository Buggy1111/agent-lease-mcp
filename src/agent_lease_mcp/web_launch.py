"""Kdo poslouchá na portu webu (WSL i Windows) – vyděleno z webui.py kvůli limitu 800 řádků (Michal 1. 12.)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

PROC_TCP_TABLES = ("/proc/net/tcp", "/proc/net/tcp6")


def listener_owned_by_me(port: int, tables: tuple[str, ...] = PROC_TCP_TABLES) -> bool | None:
    """Naslouchá na portu proces tohoto uživatele? None = nejde zjistit (není Linux /proc)."""
    found = None
    for name in tables:
        try:
            rows = Path(name).read_text().splitlines()[1:]
        except OSError:
            continue
        for row in rows:
            f = row.split()
            if len(f) > 7 and f[3] == "0A" and int(f[1].rsplit(":", 1)[1], 16) == port:   # 0A = LISTEN
                if int(f[7]) != os.getuid():
                    return False
                found = True
    return found


WSL_FORWARDERS = {"wslrelay", "wslhost", "wslservice"}


def windows_port_forwards_to_wsl(port: int) -> bool:
    """Ve WSL prohlížeč jde na localhost Windows. Když tam port drží jiný program než předávání WSL, je to cizí cíl."""
    ps = shutil.which("powershell.exe") or "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
    # Fail-closed (review #55): každá chyba dotazu ukončí skript bez koncové značky = neověřeno.
    script = ("$ErrorActionPreference = 'Stop'; "
              f"$l = @(Get-NetTCPConnection -State Listen | Where-Object {{ $_.LocalPort -eq {int(port)} }}); "
              "foreach ($c in $l) { try { (Get-Process -Id $c.OwningProcess).ProcessName } catch { 'unknown-process' } }; "
              "'AL-END'")
    try:
        out = subprocess.run([ps, "-NoProfile", "-Command", script], capture_output=True, text=True, timeout=20,
                             cwd="/mnt/c" if Path("/mnt/c").is_dir() else None, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return False   # nejde ověřit = nepředávat
    lines = [n.strip() for n in out.splitlines() if n.strip()]
    if not lines or lines[-1] != "AL-END":
        return False                   # dotaz nedoběhl celý = neověřeno
    return {n.lower() for n in lines[:-1]} <= WSL_FORWARDERS   # nic = ve Windows port nikdo nedrží (mirrored)
