"""Ochrana spojení webu (deadline čtení, reaper, strop spojení) a formát SSE (vyděleno z webui.py)."""

from __future__ import annotations

import json
import socket
import time
from threading import BoundedSemaphore, Lock, Thread

REQUEST_READ_DEADLINE = 20.0
MAX_CONNECTIONS = 64


class _DeadlineReader:
    """Obal rfile: čtení po vypršení `deadline` skončí chybou (pomalý klient = slowloris)."""

    def __init__(self, raw) -> None:
        self._raw, self.deadline = raw, float("inf")

    def _check(self) -> None:
        if time.monotonic() > self.deadline:
            raise TimeoutError("request read deadline")

    def read(self, *a):
        self._check()
        return self._raw.read(*a)

    def readline(self, *a):
        self._check()
        return self._raw.readline(*a)

    def readinto(self, b):
        self._check()
        return self._raw.readinto(b)

    def __getattr__(self, name):
        return getattr(self._raw, name)


class _Reaper:
    """Jediné vlákno hlídá termíny požadavků a po vypršení spojení zavře.

    Časový limit socketu platí na jedno `recv`; kdo kape po bajtu uvnitř jednoho řádku hlavičky,
    by ho obcházel donekonečna. Zavření socketu zvenku přeruší i blokující čtení.
    """

    def __init__(self, period: float = 1.0) -> None:
        self._deadlines: dict = {}
        self._lock = Lock()
        self._period = period
        self._thread = None

    def watch(self, conn, deadline: float) -> None:
        with self._lock:
            self._deadlines[conn] = deadline
            if self._thread is None:
                self._thread = Thread(target=self._run, name="agent-lease-web-reaper", daemon=True)
                self._thread.start()

    def release(self, conn) -> None:
        with self._lock:
            self._deadlines.pop(conn, None)

    def reap(self, now: float | None = None) -> int:
        now = time.monotonic() if now is None else now
        with self._lock:
            late = [c for c, d in self._deadlines.items() if d <= now]
            for c in late:
                del self._deadlines[c]
        for c in late:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        return len(late)

    def _run(self) -> None:
        while True:
            time.sleep(self._period)
            self.reap()


class _ConnectionCap:
    """Strop souběžných spojení před vytvořením vlákna (ThreadingHTTPServer jinak neomezuje)."""

    max_connections = MAX_CONNECTIONS

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._slots = BoundedSemaphore(self.max_connections)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


def _sse(event: str, event_id: int | None, payload: dict) -> bytes:
    lines = [f"event: {event}"]
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"data: {json.dumps(payload, ensure_ascii=False)}")
    return ("\n".join(lines) + "\n\n").encode("utf-8")


def _sse_heartbeat() -> bytes:
    return b": heartbeat\n\n"
