"""
Live chat: lokální loopback místnost nad `Store`.

Fáze 2b z docs/AGENT-BRIDGE-DEEP-RESEARCH.md. Nejmenší verze, která splní
akceptační kritéria: poslouchá jen na loopbacku, vyžaduje token, obnoví
event stream bez ztráty/zdvojení zpráv (`Last-Event-ID`), a jasně rozlišuje
`chat` (bez oprávnění) od `task` (převzetí práce).

Čte a zapisuje přímo do stejné SQLite databáze jako CLI a MCP nástroje —
broker jako jediný writer je pozdější krok (fáze 2), tohle je most k němu,
ne jeho náhrada. Proto žádné nové závislosti: jen stdlib `http.server`.

Identita `michal`: tenhle proces je jediné místo, které smí zprávy posílat
pod jménem `michal` (viz doc řádek 95). Klient token pošle, ale odesílatele
si nevybírá — je to jméno z `human-name` vedle DB (viz `ensure_human_name`).
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import webbrowser
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Lock
from urllib.parse import parse_qs, urlsplit

from .config import Settings

# Vyděleno kvůli limitu 800 řádků (Michal 1. 12.); jména zůstávají dostupná i jako webui.* (cli, testy).
from .memory_stale import with_missing
from .models import MessageKind
from .passkey import PasskeyError, Passkeys
from .store import Store
from .web_data import (  # noqa: F401
    _PROJECT_CACHE,
    HISTORY_NOISE,
    about_report,
    coordinator_report,
    db_version,
    memory_report,
    memory_version,
    open_jobs,
    project_of,
    quarantine_messages,
    quarantine_report,
    usage_report,
)
from .web_events import (  # noqa: F401
    LIVE_POLL_SECONDS,
    ROOM_SECONDS,
    SSE_HEARTBEAT_SECONDS,
    handle_events,
)
from .web_launch import (  # noqa: F401
    PROC_TCP_TABLES,
    WSL_FORWARDERS,
    listener_owned_by_me,
    windows_port_forwards_to_wsl,
)
from .web_session import (  # noqa: F401
    LOGIN_CODE_FILE,
    SESSION_COOKIE,
    SESSION_MAX_AGE_SECONDS,
    consume_login_code,
    ensure_human_name,
    issue_login_code,
    load_or_create_token,
    session_cookie_name,
)
from .web_support import (  # noqa: F401
    REQUEST_READ_DEADLINE,
    _ConnectionCap,
    _DeadlineReader,
    _Reaper,
    _sse,
    _sse_heartbeat,
)

# Statické soubory UI (portréty Ady a Noxe, ikona). Pevný seznam: žádné cesty z požadavku.
_ASSET_DIR = Path(__file__).with_name("assets")
ASSETS = {"/assets/ada.webp": ("ada.webp", "image/webp"), "/assets/nox.webp": ("nox.webp", "image/webp"),
          "/favicon.svg": ("favicon.svg", "image/svg+xml"), "/assets/wave.svg": ("wave.svg", "image/svg+xml"), "/favicon.ico": ("favicon.svg", "image/svg+xml")}

POLL_SECONDS = 0.7
MAX_SSE_CONNECTIONS = 16
REQUEST_SOCKET_TIMEOUT = 10.0


def make_handler(store: Store, settings: Settings, token: str, port: int):
    web_agent = ensure_human_name(settings)
    allowed_origins = {
        f"http://127.0.0.1:{port}", f"http://localhost:{port}", f"http://[::1]:{port}"
    }
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
    cookie_name = session_cookie_name(port)
    sse_slots = BoundedSemaphore(MAX_SSE_CONNECTIONS)
    sessions: dict[str, float] = {}
    # Cookie prohlížeč pošle i na jiný port localhostu (audit 26. 11.). Druhý klíč žije v localStorage,
    # které je oddělené podle původu (včetně portu), a chodí v hlavičce / parametru `k`.
    session_keys: dict[str, str] = {}
    passkeys = Passkeys(settings.db_path.parent, allowed_origins)
    reaper = _Reaper()
    sessions_lock = Lock()
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "agent-lease-webui/0.1"

        def setup(self) -> None:
            super().setup()
            # Platí už při parsování requestu, takže pomalý lokální klient
            # nemůže držet vlákno navždy ještě před vstupem do handleru.
            self.connection.settimeout(REQUEST_SOCKET_TIMEOUT)
            self.rfile = _DeadlineReader(self.rfile)

        def handle_one_request(self) -> None:
            # Absolutní limit na celý požadavek (hlavičky, tělo, odpověď); SSE se z hlídání vyjme sám.
            deadline = time.monotonic() + REQUEST_READ_DEADLINE
            self.rfile.deadline = deadline
            reaper.watch(self.connection, deadline)
            try:
                super().handle_one_request()
            finally:
                reaper.release(self.connection)

        def log_message(self, fmt: str, *args) -> None:
            pass  # ticho; kdo chce logy, spustí to z terminálu a uvidí je jinde

        def _security_headers(self) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", "no-store")

        def _handle_asset(self, name: str, content_type: str) -> None:
            try:
                body = (_ASSET_DIR / name).read_bytes()
            except OSError:
                return self._reject(404, "not found")
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "max-age=86400")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        # ── autentizace ─────────────────────────────────────────────────
        def _bearer_ok(self) -> bool:
            header = self.headers.get("X-Agent-Lease-Token", "")
            return bool(header) and secrets.compare_digest(header, token)

        def _session_id(self) -> str:
            try:
                return SimpleCookie(self.headers.get("Cookie", ""))[cookie_name].value
            except (CookieError, KeyError):
                return ""

        def _session_ok(self) -> bool:
            value = self._session_id()
            key = self.headers.get("X-Agent-Lease-Key") or parse_qs(urlsplit(self.path).query).get("k", [""])[0]
            now = time.monotonic()
            with sessions_lock:
                expired = [session_id for session_id, deadline in sessions.items() if deadline <= now]
                for session_id in expired:
                    del sessions[session_id]
                    session_keys.pop(session_id, None)
                stored = session_keys.get(value, "")
                return (bool(value) and sessions.get(value, 0) > now and bool(key) and bool(stored)
                        and secrets.compare_digest(key, stored))

        def _session_alive(self, session_id: str) -> bool:
            with sessions_lock:
                return sessions.get(session_id, 0) > time.monotonic()

        def _origin_ok(self) -> bool:
            # Prohlížeč posílá Origin u každého POST z fetch; bez něj nebo cizí = odmítnout.
            return self.headers.get("Origin") in allowed_origins

        def _host_ok(self) -> bool:
            # Obrana proti DNS rebindingu: cizí doména přesměrovaná na 127.0.0.1 má jiný Host.
            return self.headers.get("Host") in allowed_hosts

        def _reject(self, code: int, message: str) -> None:
            body = message.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self._security_headers()
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        # ── routování ───────────────────────────────────────────────────
        def do_GET(self) -> None:
            if not self._host_ok():
                return self._reject(403, "bad host")
            parts = urlsplit(self.path)
            qs = parse_qs(parts.query)
            if parts.path == "/":
                return self._handle_index()
            if parts.path in ASSETS:
                return self._handle_asset(*ASSETS[parts.path])
            if parts.path == "/api/events":
                return self._handle_events(qs)
            if parts.path == "/api/snapshot":
                return self._handle_snapshot(qs)
            if parts.path == "/api/knowledge":
                return self._handle_knowledge_list(qs)
            if parts.path in ("/api/usage", "/api/history", "/api/catalog", "/api/jobs", "/api/memory", "/api/quarantine"):
                if not self._session_ok():
                    return self._reject(403, "bad token")
                if parts.path == "/api/quarantine": return self._json_response(quarantine_report(store))
                if parts.path == "/api/memory":
                    return self._json_response(memory_report())
                if parts.path == "/api/jobs": return self._json_response({"jobs": open_jobs(store), "coordinator": coordinator_report(store)})
                if parts.path == "/api/catalog":
                    from .catalog import catalog_report
                    return self._json_response(catalog_report(settings.db_path.parent))
                if parts.path == "/api/usage":
                    return self._json_response(usage_report(store, settings))
                try:
                    limit = max(1, min(int(qs.get("limit", ["200"])[0]), 500))
                    before = int(qs.get("before", ["0"])[0])
                except ValueError:
                    return self._reject(400, "limit/before must be integers")
                return self._json_response({"events": store.audit_log(
                    limit=limit, before_id=before, action=qs.get("action", [""])[0][:64],
                    agent=qs.get("agent", [""])[0][:64], q=qs.get("q", [""])[0][:200],
                    exclude=() if qs.get("all", [""])[0] == "1" else HISTORY_NOISE)})
            if parts.path == "/api/about":
                if not self._session_ok():
                    return self._reject(403, "bad token")
                return self._json_response(about_report(store, settings, port))
            if parts.path == "/api/passkey":
                if not self._session_ok():
                    return self._reject(403, "bad token")
                return self._json_response({"keys": passkeys.public_list()})
            if parts.path == "/api/research":
                if not self._session_ok():
                    return self._reject(403, "bad token")
                runs = [store.research_get(r["id"]) for r in store.research_list(20)]
                return self._json_response({"research": [r for r in runs if r]})
            if parts.path == "/api/quality-log":
                if not self._session_ok():
                    return self._reject(403, "bad token")
                try:
                    log = store.quality_log(int(qs.get("run_id", ["0"])[0]),
                                            qs.get("check", [""])[0])
                except (ValueError, TypeError):
                    return self._reject(400, "invalid run")
                if log is None:
                    return self._reject(404, "log not found")
                body = log.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self._security_headers()
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self._reject(404, "not found")

        def do_POST(self) -> None:
            if not self._host_ok():
                return self._reject(403, "bad host")
            parts = urlsplit(self.path)
            if parts.path == "/session":
                return self._handle_session()
            if parts.path in ("/session/passkey-options", "/session/passkey"):
                return self._handle_passkey_login(parts.path.endswith("options"))
            if not self._origin_ok():
                return self._reject(403, "bad origin")
            if not self._session_ok():
                return self._reject(403, "bad token")
            if parts.path == "/api/send":
                return self._handle_send()
            if parts.path == "/api/retry":
                return self._handle_retry()
            if parts.path == "/api/cancel":
                return self._handle_cancel()
            if parts.path == "/api/approve":
                return self._handle_approve()
            if parts.path == "/api/approve-resume":
                return self._handle_approve_resume()
            if parts.path == "/api/approve-fix":
                return self._handle_approve_fix()
            if parts.path == "/api/quality-policy-approve":
                data = self._read_json()
                if data is None:
                    return
                try:
                    result = store.quality_human_approve_policy(web_agent, data["run_id"],
                                                                data["commit_sha"], data["reason"])
                except (ValueError, TypeError, KeyError, PermissionError):
                    return self._reject(400, "critical approval requires matching run/commit, reason and passing independent review/checks")
                return self._json_response(result)
            if parts.path in ("/api/pause", "/api/resume"):
                return self._handle_pause(parts.path.endswith("pause"))
            if parts.path in ("/api/review-grant", "/api/review-close"):
                return self._handle_review(parts.path.endswith("grant"))
            if parts.path == "/api/mode":
                data = self._read_json()
                if data is None:
                    return
                try:
                    result = store.set_mode(web_agent, str(data.get("mode", "")), str(data.get("reason", ""))[:500])
                except PermissionError as exc:
                    return self._reject(409, str(exc))
                except ValueError as exc:
                    return self._reject(400, str(exc))
                return self._json_response(result)
            if parts.path in ("/api/knowledge-add", "/api/knowledge-verdict"):
                return self._handle_knowledge_write(parts.path.endswith("add"))
            if parts.path == "/api/catalog-check":
                # Ověření připojení spouští ~25 MCP serverů (~1 GB): mimo cgroup webu (MemoryMax 512M), jedno naráz.
                exe = Path(sys.executable).with_name("agent-lease")
                try:
                    run = subprocess.run(["systemd-run", "--user", "--collect", "--quiet", "--unit=agent-lease-catalog-check",
                                          "-p", "MemoryMax=3G", f"--setenv=AGENT_LEASE_DB={settings.db_path}", "--setenv=AGENT_NAME=web",
                                          str(exe), "catalog-check"], capture_output=True, text=True, timeout=15, check=False)
                except (OSError, subprocess.TimeoutExpired):
                    return self._reject(503, "ověření nejde spustit (systemd-run)")
                if run.returncode != 0:
                    return self._reject(409, "ověření už běží" if "already" in run.stderr else "ověření se nespustilo")
                store.record(web_agent, "catalog-check", "", "")
                return self._json_response({"started": True})
            if parts.path == "/api/logout":
                session_id = self._session_id()
                with sessions_lock:
                    sessions.pop(session_id, None)
                    session_keys.pop(session_id, None)
                store.record(web_agent, "web-logout", "", "")
                self.send_response(204)
                self._security_headers()
                self.send_header("Set-Cookie", f"{cookie_name}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if parts.path in ("/api/passkey/register-options", "/api/passkey/register", "/api/passkey/remove"):
                return self._handle_passkey_manage(parts.path.rsplit("/", 1)[1])
            if parts.path == "/api/research-cancel":
                data = self._read_json()
                if data is None:
                    return
                try:  # člověk (actor=None) smí zrušit kterýkoli výzkum
                    return self._json_response({"cancelled": store.research_cancel(int(data["id"]))})
                except (KeyError, TypeError, ValueError):
                    return self._reject(400, "id required")
            self._reject(404, "not found")

        # ── handlery ────────────────────────────────────────────────────
        def _handle_index(self) -> None:
            nonce = secrets.token_urlsafe(16)
            body = PAGE_HTML.replace("<script>", f'<script nonce="{nonce}">', 1).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self._security_headers()
            self.send_header(
                "Content-Security-Policy",
                f"default-src 'self'; style-src 'unsafe-inline'; script-src 'nonce-{nonce}'; "
                "connect-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; "
                "frame-ancestors 'none'; form-action 'none'",
            )
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _handle_session(self) -> None:
            # Browser načte token z URL fragmentu (ten se neposílá serveru),
            # ihned jej odstraní a jednou vymění za skriptu nepřístupnou cookie.
            if (
                self.headers.get("Origin") not in allowed_origins
                or self.headers.get("Host") not in allowed_hosts
            ):
                return self._reject(403, "bad origin")
            if not (self._bearer_ok() or consume_login_code(settings, self.headers.get("X-Agent-Lease-Token", ""))):
                return self._reject(403, "bad token")
            self._issue_session()

        def _issue_session(self) -> None:
            session_id, session_key = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            with sessions_lock:
                sessions[session_id] = time.monotonic() + SESSION_MAX_AGE_SECONDS
                session_keys[session_id] = session_key
            self.send_response(204)
            self._security_headers()
            self.send_header("X-Agent-Lease-Key", session_key)
            self.send_header(
                "Set-Cookie",
                f"{cookie_name}={session_id}; HttpOnly; SameSite=Strict; Path=/; "
                f"Max-Age={SESSION_MAX_AGE_SECONDS}",
            )
            self.send_header("Content-Length", "0")
            self.end_headers()
        def _handle_passkey_login(self, options: bool) -> None:
            """Přihlášení Windows Hello (PIN): bez session, ale jen z povoleného původu a s omezením pokusů."""
            if (self.headers.get("Origin") not in allowed_origins
                    or self.headers.get("Host") not in allowed_hosts):
                return self._reject(403, "bad origin")
            if passkeys.blocked():
                return self._reject(429, "too many failed attempts; wait 5 minutes or use the desktop icon")
            data = self._read_json()
            if data is None:
                return
            try:
                if options:
                    return self._json_response(passkeys.login_options())
                key = passkeys.login(data)
            except PasskeyError as exc:
                passkeys.failed()
                store.record(web_agent, "web-login-passkey-failed", "", str(exc)[:200])
                return self._reject(403, "Windows Hello login failed")
            store.record(web_agent, "web-login-passkey", "", key["name"])
            self._issue_session()

        def _handle_passkey_manage(self, action: str) -> None:
            data = self._read_json()
            if data is None:
                return
            try:
                if action == "register-options":
                    return self._json_response(passkeys.register_options(web_agent))
                if action == "register":
                    key = passkeys.register(data)
                    store.record(web_agent, "web-passkey-added", "", key["name"])
                    return self._json_response(key)
                if not passkeys.remove(str(data.get("id", ""))):
                    return self._reject(404, "no such key")
                store.record(web_agent, "web-passkey-removed", "", str(data.get("id", ""))[:80])
                return self._json_response({"removed": True})
            except PasskeyError as exc:
                return self._reject(400, str(exc))

        def _handle_snapshot(self, qs: dict[str, list[str]]) -> None:
            if not self._session_ok():
                return self._reject(403, "bad token")
            try:
                since = max(0, int(qs.get("since", ["0"])[0]))
            except ValueError:
                return self._reject(400, "since must be an integer")
            payload = {
                "me": web_agent,
                "messages": quarantine_messages(store, (
                    store.inbox(since_id=since, limit=200)
                    if since else store.latest_messages(limit=200)
                )),
                "peers": store.peers(),
                "claims": [c.as_dict() for c in store.claims()],
                "board": store.board(),
                "paused": store.paused(),
                "mode": store.mode(),
                "reviews": store.reviews(limit=30),
                "reviews_all": store.reviews(limit=200, include_closed=True),   # Přehled: postup i u uzavřených
                "projects": {},
                "quality_runs": store.quality_runs(limit=30),
                "quality_requests": store.quality_requests(limit=30),
            }
            payload["projects"] = {r["repo"]: project_of(r["repo"]) for r in payload["reviews_all"] if r.get("repo")}
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._security_headers()
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict | None:
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                length = -1
            if length <= 0 or length > 8192:
                self._reject(400, "empty or too long body")
                return None
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                self._reject(400, "invalid JSON")
                return None
            if not isinstance(data, dict):
                self._reject(400, "JSON body must be an object")
                return None
            return data

        def _json_response(self, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._security_headers()
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _handle_send(self) -> None:
            data = self._read_json()
            if data is None:
                return
            text = str(data.get("text", "")).strip()
            kind = str(data.get("kind", "chat"))
            recipient = str(data.get("to", "") or "").strip()
            if not text:
                return self._reject(400, "empty text")
            try:
                kind_enum = MessageKind(kind)
            except ValueError:
                return self._reject(400, f"unknown kind: {kind}")
            if kind_enum == MessageKind.BROADCAST:
                recipient = "*"
            elif not recipient:
                return self._reject(400, "chat/task/control needs 'to'")
            message_id = store.send(web_agent, recipient, text, kind=kind_enum)
            store.heartbeat(web_agent, cwd=os.getcwd())
            self._json_response({"id": message_id})

        def _handle_retry(self) -> None:
            data = self._read_json()
            if data is None:
                return
            try:
                message_id = int(data["id"])
                recipient = str(data["to"]).strip()
                not_before, accepted_at = float(data.get("not_before", 0)), data.get("accepted_at")
                accepted_at = None if accepted_at is None else float(accepted_at)
            except (KeyError, TypeError, ValueError):
                return self._reject(400, "retry needs a valid 'id' and 'to'")
            if not (store.retry(message_id, recipient, not_before=not_before) if accepted_at is None
                    else store.release_accepted(message_id, recipient, accepted_at)):
                return self._reject(409, "task is not in a state that can be retried")
            self._json_response({"id": message_id, "state": "pending"})

        def _handle_cancel(self) -> None:
            data = self._read_json()
            if data is None:
                return
            try:
                message_id = int(data["id"])
                recipient = str(data["to"]).strip()
            except (KeyError, TypeError, ValueError):
                return self._reject(400, "cancel needs a valid 'id' and 'to'")
            if not recipient:
                return self._reject(400, "cancel needs a valid 'id' and 'to'")
            try:
                cancelled = store.cancel(message_id, recipient)
            except (OSError, RuntimeError):
                return self._reject(503, "Cancellation requested, but stopping could not be "
                                    "confirmed. Check the running worker before continuing.")
            if not cancelled:
                return self._reject(409, "task can no longer be cancelled or does not exist")
            self._json_response({"id": message_id, "state": "cancelled"})

        def _handle_approve(self) -> None:
            """Člověk schválí úkol z karantény (jen přihlášená lidská session)."""
            data = self._read_json()
            if data is None:
                return
            try:
                message_id = int(data["id"])
                recipient = str(data["to"]).strip()
                reason = str(data.get("reason", "")).strip()
            except (KeyError, TypeError, ValueError):
                return self._reject(400, "approve needs a valid 'id' and 'to'")
            if not recipient or not reason:
                return self._reject(400, "approve needs 'id', 'to' and a reason")
            if not store.approve_quarantine(message_id, recipient, web_agent, reason):
                return self._reject(409, "only a pending chat or task held back by quarantine can be approved")
            self._json_response({"id": message_id, "state": "pending", "approved": True})

        def _handle_approve_resume(self) -> None:
            """Člověk povolí jeden pokus navázat na checkpoint přes změněnou kopii (A6)."""
            data = self._read_json()
            if data is None:
                return
            try:
                message_id = int(data["id"])
                recipient = str(data["to"]).strip()
                reason = str(data.get("reason", "")).strip()
            except (KeyError, TypeError, ValueError):
                return self._reject(400, "approve-resume needs a valid 'id' and 'to'")
            if not recipient or not reason:
                return self._reject(400, "approve-resume needs 'id', 'to' and a reason")
            if not store.approve_checkpoint_resume(message_id, recipient, web_agent, reason):
                return self._reject(409, "only a task held back by its checkpoint can be resumed")
            self._json_response({"id": message_id, "state": "pending", "resume_approved": True})

        def _handle_approve_fix(self) -> None:
            """Člověk povolí jeden zápisový běh opravy (C1a); politiku nenahrazuje."""
            data = self._read_json()
            if data is None:
                return
            try:
                message_id = int(data["id"])
                recipient = str(data["to"]).strip()
                reason = str(data.get("reason", "")).strip()
            except (KeyError, TypeError, ValueError):
                return self._reject(400, "approve-fix needs a valid 'id' and 'to'")
            if not recipient or not reason:
                return self._reject(400, "approve-fix needs 'id', 'to' and a reason")
            if not store.approve_fix(message_id, recipient, web_agent, reason):
                return self._reject(409, "only a fix that has not run, or was held by its gate, can be approved")
            self._json_response({"id": message_id, "state": "pending", "fix_approved": True})

        def _handle_review(self, grant: bool) -> None:
            """Člověk u review (B4): povolit ještě jedno kolo po eskalaci, nebo uzavřít."""
            data = self._read_json()
            if data is None:
                return
            try:
                review_id = int(data["id"])
                reason = str(data.get("reason", "")).strip()
            except (KeyError, TypeError, ValueError):
                return self._reject(400, "review action needs a valid 'id'")
            try:
                if grant:
                    result = store.review_grant_cycle(web_agent, review_id, reason)
                else:
                    result = store.review_human_close(web_agent, review_id, reason)
            except KeyError:
                return self._reject(404, "no such review")
            except ValueError as exc:
                return self._reject(409, str(exc))
            self._json_response(result)

        def _handle_knowledge_list(self, qs: dict[str, list[str]]) -> None:
            """D1: hledání (`q`) nebo nejnovější záznamy sdílené paměti."""
            if not self._session_ok():
                return self._reject(403, "bad token")
            q, project, status = (qs.get(k, [""])[0] for k in ("q", "project", "status"))
            try:
                if q:
                    entries = store.knowledge_human_search(q, project=project, include_retired=True, limit=50,
                                                     status=status)
                else:
                    entries = store.knowledge_list(project=project, status=status, limit=100)
            except ValueError as exc:
                return self._reject(400, str(exc))
            self._json_response({"entries": with_missing(entries)})   # + cesty, které už neexistují

        def _handle_knowledge_write(self, add: bool) -> None:
            """D1: člověk zapíše záznam, nebo ho ověří / zamítne / označí za zastaralý."""
            data = self._read_json()
            if data is None:
                return
            text = {k: str(data.get(k, "")) for k in
                    ("symptom", "cause", "solution", "project", "evidence", "verdict", "note")}
            try:
                if add:
                    result = store.knowledge_human_add(
                        web_agent, text["symptom"], text["cause"], text["solution"],
                        text["project"], text["evidence"])
                else:
                    result = store.knowledge_human_verdict(
                        web_agent, int(data["id"]), text["verdict"], text["evidence"], text["note"])
            except KeyError:
                return self._reject(404, "no such entry")
            except PermissionError as exc:
                return self._reject(409, str(exc))
            except (TypeError, ValueError) as exc:
                return self._reject(400, str(exc))
            self._json_response(result)

        def _handle_pause(self, stop: bool) -> None:
            """Nouzové zastavení / obnovení. Obnovit smí jen člověk – proto jen tady."""
            data = self._read_json()
            if data is None:
                return
            reason = str(data.get("reason", "")).strip()[:500]
            if stop:
                try:
                    store.pause(web_agent, reason)
                except (OSError, RuntimeError):
                    return self._reject(503, "Pause requested, but stopping could not be confirmed. "
                                        "Check the running workers before continuing.")
            else:
                store.resume(web_agent, reason)
            self._json_response({"paused": stop})

        def _handle_events(self, qs: dict[str, list[str]]) -> None:
            return handle_events(self, qs, store, settings, sse_slots, reaper)

    Handler.sse_slots = sse_slots
    Handler.sessions = sessions
    Handler.session_keys = session_keys
    Handler.passkeys = passkeys
    Handler.reaper = reaper
    Handler.sessions_lock = sessions_lock
    return Handler


# Stránka žije v souborech web/index.html, app.css a app.js (refaktoring 27. 11.); server je skládá do
# jednoho dokumentu, aby zůstala jedna odpověď s CSP nonce pro jediný inline skript.
_WEB_DIR = Path(__file__).with_name("web")


def _load_page() -> str:
    shell = (_WEB_DIR / "index.html").read_text(encoding="utf-8")
    # Michal 1. 12.: max 800 řádků na soubor → CSS a JS po částech (web/css, web/js), skládané v pořadí jmen.
    css = "".join(p.read_text(encoding="utf-8") for p in sorted((_WEB_DIR / "css").glob("*.css")))
    js = "".join(p.read_text(encoding="utf-8") for p in sorted((_WEB_DIR / "js").glob("*.js")))
    return shell.replace("{{CSS}}", css, 1).replace("{{JS}}", js, 1)


PAGE_HTML = _load_page()


def _is_wsl() -> bool:
    try:
        return "microsoft" in Path("/proc/version").read_text(errors="ignore").lower()
    except OSError:
        return False


def open_url(url: str) -> bool:
    """Ve WSL otevře prohlížeč ve Windows (`webbrowser` by spustil linuxový ve WSLg, 26. 11.)."""
    if _is_wsl():
        cmd = shutil.which("cmd.exe") or "/mnt/c/Windows/System32/cmd.exe"
        if Path(cmd).exists():
            try:
                # URL jde jako argument procesu, ne přes shell; token je urlsafe (bez znaků, které cmd vykládá).
                subprocess.run([cmd, "/c", "start", "", url], cwd="/mnt/c" if Path("/mnt/c").is_dir() else None,
                               check=True, timeout=20, capture_output=True)
                return True
            except (OSError, subprocess.SubprocessError):
                pass
    return webbrowser.open(url)


def login(port: int = 8765) -> int:
    """`agent-lease web-login`: otevře už běžící web (služba agent-lease-web) přihlášený, token nevypisuje."""
    owner = listener_owned_by_me(port)
    if owner is not True:
        # Kód by přes prohlížeč dostala stránka toho, kdo port drží (location.hash) — posílá se jen na ověřený port.
        print(f"Web na http://localhost:{port}/ neběží pod tímto uživatelem (nebo to nejde ověřit). "
              "Spusť: systemctl --user start agent-lease-web", file=sys.stderr)
        return 2 if owner is False else 1
    if _is_wsl() and not windows_port_forwards_to_wsl(port):
        print(f"Port {port} ve Windows drží jiný program než WSL. Kód neposílám.", file=sys.stderr)
        return 2
    try:
        socket.create_connection(("127.0.0.1", port), timeout=2).close()
    except OSError:
        print(f"Web na http://localhost:{port}/ neběží. Spusť: systemctl --user start agent-lease-web",
              file=sys.stderr)
        return 1
    settings = Settings.from_env()
    load_or_create_token(settings)
    if not open_url(f"http://localhost:{port}/#token={issue_login_code(settings)}"):
        print("Prohlížeč se nepodařilo otevřít.", file=sys.stderr)
        return 1
    print(f"Otevřeno: http://localhost:{port}/ (přihlášení platí {SESSION_MAX_AGE_SECONDS // 86400} dní)")
    return 0


def run(host: str = "127.0.0.1", port: int = 8765, *, open_browser: bool = False) -> int:
    settings = Settings.from_env()
    store = Store(settings=settings)
    token = load_or_create_token(settings)
    handler = make_handler(store, settings, token, port)
    server = type("CappedServer", (_ConnectionCap, ThreadingHTTPServer), {})((host, port), handler)
    server.daemon_threads = True
    url = f"http://{host}:{port}/"
    print(f"Live room at {url}")
    if open_browser:
        if not open_url(f"{url}#token={issue_login_code(settings)}"):
            print("Could not open a browser. Run `agent-lease web-login` once a browser is available.",
                  file=sys.stderr)
    else:
        print("To log in safely, run again with --open.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agent-lease-webui", description="Local live web room for agent-lease")
    parser.add_argument("--host", default="127.0.0.1", help="loopback only — never 0.0.0.0")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", dest="open_browser")
    args = parser.parse_args(argv)
    if args.host not in ("127.0.0.1", "::1", "localhost"):
        print("Refused: the live room may only listen on loopback.", file=sys.stderr)
        return 2
    return run(args.host, args.port, open_browser=args.open_browser)


if __name__ == "__main__":
    raise SystemExit(main())
