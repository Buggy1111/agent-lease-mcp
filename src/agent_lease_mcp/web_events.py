"""Živý stream událostí webu (SSE) – vyděleno z webui.py kvůli limitu 800 řádků (Michal 1. 12.)."""

from __future__ import annotations

import time

from .config import Settings
from .store import Store
from .web_data import db_version, memory_version, project_of, quarantine_messages
from .web_support import _sse, _sse_heartbeat

LIVE_POLL_SECONDS = 0.25   # jak rychle poznáme zápis do DB (stat souboru, bez dotazu)
ROOM_SECONDS = 5.0         # i bez změny: obnoví „před N s“, stáří dat a limity
SSE_HEARTBEAT_SECONDS = 10.0


def handle_events(self, qs: dict[str, list[str]], store: Store, settings: Settings, sse_slots, reaper) -> None:
    """SSE /api/events: zprávy po jedné, room po každé změně DB nebo paměti (vyděleno z webui.Handler)."""
    if not self._session_ok():
        return self._reject(403, "bad token")
    # Last-Event-ID má přednost před ?since= — to je to, co prohlížeč
    # pošle sám při reconnectu, a je to spolehlivější než náš JS.
    last_event_id = self.headers.get("Last-Event-ID")
    try:
        since = max(
            0, int(last_event_id) if last_event_id else int(qs.get("since", ["0"])[0])
        )
    except ValueError:
        return self._reject(400, "since/Last-Event-ID must be an integer")

    if not sse_slots.acquire(blocking=False):
        return self._reject(503, "too many event streams")

    try:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self._security_headers()
        self.send_header("Cache-Control", "no-cache, no-store")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        next_room_at = 0.0
        next_heartbeat_at = 0.0
        stream_session = self._session_id()
        reaper.release(getattr(self, "connection", None))   # stream je dlouhý záměrně; hlídá ho platnost přihlášení
        last_version, backlog = None, False
        last_memory, next_memory_at = None, 0.0
        while self._session_alive(stream_session):   # po vypršení přihlášení stream skončí
            # Skutečně živě (Michal 27. 11.): každý zápis do DB mění soubor (journal DELETE),
            # takže změnu poznáme hned a pošleme ji; bez změny jen levná kontrola času souboru.
            version = db_version(settings.db_path)
            changed = version != last_version
            last_version = version
            if time.monotonic() >= next_memory_at:   # poznámky agentů nejsou v DB: stat ~190 souborů 1× za s
                next_memory_at = time.monotonic() + 1.0
                memory = memory_version()
                changed = changed or (last_memory is not None and memory != last_memory)
                last_memory = memory
            # Plná dávka = možná další čekají; fallback čte inbox i bez změny verze (mtime^size není bezkolizní).
            drain = changed or backlog or time.monotonic() >= next_room_at
            messages = quarantine_messages(store, store.inbox(since_id=since, limit=200)) if drain else []
            backlog = len(messages) >= 200
            for message in messages:
                self.wfile.write(_sse("message", message["id"], message))
                since = max(since, message["id"])
            if messages:
                self.wfile.flush()

            now = time.monotonic()
            if changed or now >= next_room_at:
                room = {
                    "version": version,
                    "peers": store.peers(),
                    "claims": [c.as_dict() for c in store.claims()],
                    "board": store.board(),
                    # Bez stavu pauzy by živá aktualizace přepsala tlačítko
                    # „Obnovit" na „Zastavit" a člověk by stop zapnul znovu.
                    "paused": store.paused(),
                    "reviews": store.reviews(limit=30),
                    "mode": store.mode(),
                    "reviews_all": store.reviews(limit=200, include_closed=True),   # Přehled: postup i u uzavřených
                    "quality_runs": store.quality_runs(limit=30),
                    "quality_requests": store.quality_requests(limit=30),
                    "messages": quarantine_messages(store, store.latest_messages(limit=200)),
                    "memory_version": memory_version(),   # Paměť se obnoví hned po změně poznámky
                }
                room["projects"] = {r["repo"]: project_of(r["repo"]) for r in room["reviews_all"] if r.get("repo")}
                self.wfile.write(_sse("room", None, room))
                self.wfile.flush()
                next_room_at = now + ROOM_SECONDS

            if now >= next_heartbeat_at:
                self.wfile.write(_sse_heartbeat())
                self.wfile.flush()
                next_heartbeat_at = now + SSE_HEARTBEAT_SECONDS

            if not backlog:
                time.sleep(LIVE_POLL_SECONDS)
    except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
        return  # klient zavřel kartu nebo se prohlížeč odpojil
    finally:
        sse_slots.release()
