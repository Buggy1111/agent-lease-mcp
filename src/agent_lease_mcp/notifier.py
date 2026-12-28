"""
Upozornění na telefon (Telegram), když je potřeba člověk.

Posílá se jen to, co vyžaduje pozornost, a každá událost nejvýše jednou:
- zpráva/úkol, který nikdo nepotvrdil déle než N sekund,
- úkol přesunutý kvůli limitu agenta, nově nahlášený limit,
- zpráva zadržená screeningem,
- úkol ve stavu needs_review / failed / dead_letter.

Token a chat ID jen z prostředí (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`).
Bez nich `--dry` vypíše, co by se poslalo. Selhání odeslání nezablokuje nic a
událost se neoznačí jako odeslaná, takže se zkusí znovu.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from .broker import open_store
from .config import Settings, human_name
from .hygiene import redact

AUDIT_WINDOW_SECONDS = 86400  # po delším výpadku neposílat týdny staré limity
CONFIG_ERROR = -1


def collect(store, *, overdue_seconds: int = 300) -> list[tuple[str, str]]:
    """(klíč, text) čekajících upozornění. Čistě čtení + dedupe tabulka."""
    out: list[tuple[str, str]] = []
    events: list[dict] = []
    for m in store.overdue(overdue_seconds):
        text = (f"⏳ {m['to']} has not acknowledged #{m['id']} for {m['waiting_seconds'] // 60} min "
                f"from {m['from']} ({m['problem']}): {m['text'][:80]}")
        out.append((f"overdue:{m['id']}", text))
    since = 0
    while batch := store.recent_audit(("failover", "limit"), since_id=since, limit=200):
        since = batch[-1]["id"]
        events += [a for a in batch if a["at"] >= time.time() - AUDIT_WINDOW_SECONDS]
    for a in events:
        icon = "↪" if a["action"] == "failover" else "⏸"
        out.append((f"audit:{a['id']}", f"{icon} {a['agent']}: {a['action']} {a['detail']}"))
    human = human_name(store.db_path)
    for m in store.latest_messages(limit=200):
        if m["agent"] == "broker" and m["recipient"] == human and "held back" in m["text"]:
            out.append((f"quarantine:{m['id']}", m["text"]))
    for r in store.needs_review_list():
        out.append((f"review:{r['id']}:{int(r['updated_at'])}",
                    f"🔎 #{r['id']} for {r['to']} needs review: {r['error'] or r['text'][:80]}"))
    return out


def send_telegram(token: str, chat_id: str, text: str, *, base: str = "https://api.telegram.org",
                  timeout: float = 10.0) -> bool:
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": redact(text)[:3500]}).encode()
    req = urllib.request.Request(f"{base}/bot{token}/sendMessage", data=data)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return bool(json.load(resp).get("ok"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return False


def run_once(store, *, overdue_seconds: int, dry: bool, sender=send_telegram) -> int:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN", ""), os.environ.get("TELEGRAM_CHAT_ID", "")
    sent = 0
    for key, text in collect(store, overdue_seconds=overdue_seconds):
        if dry:
            print(f"[dry] {key}: {text}")
            continue
        if not (token and chat):
            print("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set (try --dry).", file=sys.stderr)
            return CONFIG_ERROR
        with open(store.db_path.parent / "notify.lock", "a") as lock:  # druhý notifier počká a pak přeskočí
            fcntl.flock(lock, fcntl.LOCK_EX)
            if store.was_notified(key):
                continue
            # Značka až po odeslání: pád mezi tím upozornění zopakuje, ale nikdy nezahodí.
            if sender(token, chat, text):
                store.mark_notified(key)
                sent += 1
    return sent


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="agent-lease-notify")
    p.add_argument("--dry", action="store_true")
    p.add_argument("--loop", action="store_true", help="keep running (every 60 s)")
    p.add_argument("--overdue", type=int, default=300, help="alert after this many seconds without acknowledgement")
    args = p.parse_args(argv)
    store = open_store(Settings.from_env())
    if not args.loop:
        res = run_once(store, overdue_seconds=args.overdue, dry=args.dry)
        return 2 if res == CONFIG_ERROR else 0
    while True:
        run_once(store, overdue_seconds=args.overdue, dry=args.dry)
        time.sleep(60)


if __name__ == "__main__":
    sys.exit(main())
