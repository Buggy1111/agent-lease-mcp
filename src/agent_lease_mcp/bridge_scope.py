"""Pozná headless běh mostu, který smí jen svůj úkol (2. 12. 2026: běh #2594 převzal #2596–#2604).

Most dá příkazu AGENT_LEASE_BRIDGE_TASK. Hooky ho dědí přímo; MCP server stdio ho od Codexu
nedostane (Codex předává serverům jen vyjmenované proměnné), proto se hledá i u předků
v /proc. Pojistka správnosti, ne bezpečnostní hranice: jen omezuje, nic nepovoluje.
"""

from __future__ import annotations

import os
from pathlib import Path

ENV = "AGENT_LEASE_BRIDGE_TASK"
_KEY = ENV.encode() + b"="


def bridge_task(max_depth: int = 8) -> str:
    """Číslo úkolu, pro který běží tento (nebo nadřazený) headless běh; jinak ""."""
    value = os.environ.get(ENV, "")
    pid = os.getppid()
    for _ in range(max_depth):
        if value or pid <= 1:
            break
        try:
            env = Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
            value = next((item[len(_KEY):].decode() for item in env if item.startswith(_KEY)), "")
            pid = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
    return value if value.isdigit() else ""
