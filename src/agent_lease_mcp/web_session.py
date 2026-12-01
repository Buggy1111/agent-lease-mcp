"""Přístup na web: hlavní token, jednorázový přihlašovací kód, jméno člověka (vyděleno z webui.py)."""

from __future__ import annotations

import os
import secrets
import time
from pathlib import Path

from .config import HUMAN_AGENT, HUMAN_NAME_FILE, Settings, human_name

SESSION_COOKIE = "agent_lease_session"


def session_cookie_name(port: int) -> str:
    """Cookies prohlížeč neodděluje podle portu: dva weby na jednom stroji (8765 a náhled) by si přihlášení
    přepisovaly (21. 11.). Výchozí port si jméno ponechá, ať stávající přihlášení dál platí."""
    return SESSION_COOKIE if port == 8765 else f"{SESSION_COOKIE}_{port}"


SESSION_MAX_AGE_SECONDS = 7 * 86400   # web běží trvale jako služba; přihlášení stačí jednou týdně (Michal 26. 11.)


def _token_path(settings: Settings) -> Path:
    return settings.db_path.parent / "webui.token"


def load_or_create_token(settings: Settings) -> str:
    """
    Token žije vedle DB, ne v env — přežije restart procesu i terminálu.

    Vytváří se atomicky rovnou na 0600 (`O_EXCL`), ne `write_text` + dodatečný
    `chmod` — mezi těma dvěma kroky (nebo když proces spadne přesně mezi nimi)
    by soubor chvíli ležel na default umasku. Adresář dostává 0700 ze stejného
    důvodu; existující volnější práva na obou opravíme, ne jen na nových.
    """
    path = _token_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)  # mkdir mode neplatí, když adresář už existoval
    if path.exists():
        existing = path.read_text().strip()
        if existing:
            path.chmod(0o600)
            return existing
    token = secrets.token_urlsafe(32)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        # Závod: mezi `exists()` a `open()` token vytvořil jiný proces (druhý
        # start webui skoro současně) — použij, co napsal on, ne přepisuj.
        existing = path.read_text().strip()
        if existing:
            path.chmod(0o600)
            return existing
        raise
    with os.fdopen(fd, "w") as handle:
        handle.write(token)
    return token


LOGIN_CODE_FILE = "webui.login"
LOGIN_CODE_SECONDS = 120


def issue_login_code(settings: Settings) -> str:
    """Jednorázový kód na 2 min pro odkaz do prohlížeče: hlavní token se tak nedostane do URL ani historie."""
    code = secrets.token_urlsafe(32)
    path = settings.db_path.parent / LOGIN_CODE_FILE
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(f"{LOGIN_CODE_FILE}.{secrets.token_hex(8)}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(f"{code} {time.time() + LOGIN_CODE_SECONDS:.0f}")
    os.replace(tmp, path)   # platí jen poslední vydaný kód
    return code


def consume_login_code(settings: Settings, code: str) -> bool:
    path = settings.db_path.parent / LOGIN_CODE_FILE
    try:
        stored, expires = path.read_text().split()
    except (OSError, ValueError):
        return False
    if not code or not secrets.compare_digest(code, stored) or time.time() > float(expires):
        return False
    try:
        path.unlink()           # jednorázový: kdo kód smaže první, ten se přihlásí
    except FileNotFoundError:
        return False
    return True


def ensure_human_name(settings: Settings) -> str:
    """
    Jméno člověka pro místnost, uložené vedle DB (0600). Zakládá ho jen web UI —
    agenti ho čtou, ale přes vlastní prostředí ho změnit nemohou.
    """
    path = settings.db_path.parent / HUMAN_NAME_FILE
    if not path.exists():
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(HUMAN_AGENT)
    return human_name(settings.db_path)
