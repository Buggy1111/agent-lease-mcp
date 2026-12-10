"""Report zastaralé paměti (posudek Anthropic, 2. 12. 2026): poznámky odkazující na cesty, které už nejsou.

Jen čtení. Hledá cesty pod domovem tohoto uživatele (`~/…`, `/home/<on>/…`) a ověří, že existují. Nic nepřepisuje;
o opravě rozhoduje člověk nebo agent, kterému to řekne. Cesty mimo domov (i domovy jiných strojů, třeba
`/home/bot`) a zkrácené zápisy s `...` se nezkoumají.
"""

from __future__ import annotations

import re
from pathlib import Path

MAX_PATHS = 20
_PATH = re.compile(r"(?<![\w/~.-])~?(?:/[\w.@+-]+)+")   # filtr na vlastní domov je níž


def _inside(path: Path, home: Path) -> bool:
    """Cesta po rozvinutí symlinků zůstane pod domovem (neexistující část se nerozvíjí)."""
    try:
        return path.resolve().is_relative_to(home.resolve())
    except (OSError, RuntimeError):
        return False


def missing_paths(text: str, home: Path) -> list[str]:
    """Cesty pod domovem zmíněné v textu, které neexistují (nejvýš MAX_PATHS, v pořadí výskytu)."""
    out: list[str] = []
    for match in _PATH.finditer(text or ""):
        raw = match.group(0).rstrip(".,:;")
        if "/..." in raw or not raw.startswith(("~/", f"{home}/")):
            continue
        path = Path(str(home) + raw[1:]) if raw.startswith("~") else Path(raw)
        if raw in out or ".." in path.parts or not _inside(path, home):
            continue   # review #80: ../ ani symlink ven z domova se nezkoumá
        try:   # Python 3.14: Path.exists() u příliš dlouhého jména vrací False, nevyhodí OSError
            path.stat()
            exists = True
        except (FileNotFoundError, NotADirectoryError):
            exists = False
        except OSError:   # třeba příliš dlouhé jméno: přeskočit, ne shodit report
            continue
        if not exists:
            out.append(raw)
            if len(out) >= MAX_PATHS:
                break
    return out


def stale_report(memory: dict, knowledge: list[dict], home: Path) -> list[dict]:
    """[{source, id, title, missing}] pro poznámky Ady/Noxe a záznamy knowledge s neexistující cestou."""
    rows = []
    for agent in ("ada", "nox"):
        for note in memory.get(agent, []):
            if missing := missing_paths(note.get("body", ""), home):
                rows.append({"source": agent, "id": note["id"], "title": note["name"], "missing": missing})
    for entry in knowledge:
        text = "\n".join(str(entry.get(k, "")) for k in ("symptom", "cause", "solution", "evidence"))
        if missing := missing_paths(text, home):
            rows.append({"source": "knowledge", "id": f"#{entry['id']}", "title": entry["symptom"], "missing": missing})
    return rows


def with_missing(entries: list[dict], home: Path | None = None) -> list[dict]:
    """Záznamy knowledge pro web doplněné o `missing` (cesty, které už neexistují)."""
    home = home or Path.home()
    return [{**e, "missing": missing_paths("\n".join(str(e.get(k, "")) for k in ("symptom", "cause", "solution", "evidence")),
                                           home)} for e in entries]
