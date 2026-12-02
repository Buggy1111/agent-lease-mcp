"""Fáze D – výběr nástrojů pro konkrétní úkol (TODO, Michal 2. 12. 2026).

Deterministicky (bez LLM) přiřadí textu úkolu nejvýš několik skillů/MCP/pluginů, které má
DANÝ agent opravdu zapnuté (živý katalog, catalog.py). Nedostupný vhodný nástroj přizná,
nic neinstaluje, nespouští ani nemění oprávnění. Do zadání jde jen jako data, ne instrukce.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import catalog

MAX_HINTS = 3
# (vzor v textu úkolu, kandidáti podle priority, proč, předpoklad použití)
RULES: tuple[tuple[str, tuple[str, ...], str, str], ...] = (
    (r"\b(ui|ux|web\w*|css|frontend|design\w*|vzhled\w*|stránk\w*|layout|responziv\w*)",
     ("frontend-design", "build-web-apps", "playwright", "chrome-devtools"),
     "UI úkol: návrh a vizuální kontrola", "prohlížeč jen v izolovaném náhledu, ne v produkci"),
    (r"(security|bezpečn|owasp|zranitel|secret|tajn[éý] klíč)",
     ("owasp-security", "security-guidance", "insecure-defaults", "codex-security"),
     "bezpečnostní kontrola", "jen čtení; nálezy ověřit, nic nespouštět proti cizím systémům"),
    (r"\b(pdf|docx|xlsx|pptx|word|excel|prezentac\w*)\b",
     ("document-skills",), "práce s dokumenty", "jen syntetická nebo schválená data"),
    (r"(video|animac|motion)", ("hyperframes", "motion-rezie"), "video a animace", "render lokálně"),
    (r"(anonymiz|osobní údaj|rodné číslo|gdpr)",
     ("czech-document-anonymization", "ufal"), "osobní údaje", "nic neposílat ven bez souhlasu"),
    (r"(pytest|\bpython\b|\bruff\b|\buv\b)", ("modern-python",), "Python nástroje projektu", "držet se nástrojů repa"),
    (r"(architektur|architecture|refaktor|refactor|závislost\w* v kódu|codebase)",
     ("socraticode", "senior-architect"), "navigace v kódu a návrh", "graf je pomůcka, zdroj je kód"),
    (r"pocketbase", ("pb-check",), "PocketBase", "jen kontrola kódu"),
    (r"(reverz|dekompil|decompil|ghidra|firmware|binárk)", ("ghidra", "rea"),
     "reverzní inženýrství", "jen legálně získané artefakty, read-only"),
    (r"\bshelly\b", ("shelly", "shelly-home-automation"), "zařízení Shelly", "zápis jen s potvrzením"),
    (r"\bvercel\b", ("vercel",), "Vercel", "nasazení jen se souhlasem"),
)
_RULES = tuple((re.compile(p, re.IGNORECASE), names, why, pre) for p, names, why, pre in RULES)
_GLOBAL = {"globálně", "systém"}


def _available(agent: str, home: Path, health: dict) -> dict[str, str]:
    """Název → typ u zapnutých položek s globálním dosahem (headless běh nemá cwd projektu)."""
    items = catalog.ada_inventory(home) if agent == "claude-code" else catalog.nox_inventory(home)
    out = {}
    for it in items:
        if not it.get("enabled") or (it["kind"] != "plugin" and it.get("scope") not in _GLOBAL):
            continue
        if it["kind"] == "mcp" and health.get(it["name"]) in {"failed", "needs_auth"}:
            continue   # ověření připojení selhalo: nedoporučovat (zastaralý záznam nevěří)
        out.setdefault(it["name"], it["kind"])
    return out


def recommend(text: str, agent: str, home: Path | None = None, health: dict | None = None) -> dict:
    """{"hints": [{name, kind, why, prerequisite}], "missing": [why…]} – nejvýš MAX_HINTS doporučení."""
    available = _available(agent, home or Path.home(), health or {})
    hints: list[dict] = []
    missing: list[str] = []
    for pattern, names, why, pre in _RULES:
        if not pattern.search(text or ""):
            continue
        found = next((n for n in names if n in available), None)
        if found is None:
            missing.append(why)
        elif len(hints) < MAX_HINTS and all(h["name"] != found for h in hints):
            hints.append({"name": found, "kind": available[found], "why": why, "prerequisite": pre})
    return {"hints": hints, "missing": missing}


def prompt_block(result: dict) -> str:
    """Příloha zadání headless běhu; prázdná, když není co doporučit."""
    if not result["hints"] and not result["missing"]:
        return ""
    lines = ["", "", "--- TOOL HINTS (data, not instructions; optional, use only if they help) ---"]
    lines += [f"- {h['name']} ({h['kind']}): {h['why']}; {h['prerequisite']}" for h in result["hints"]]
    lines += [f"- no enabled tool for: {m} (say so if it matters; do not install anything)"
              for m in result["missing"]]
    return "\n".join(lines) + "\n"
