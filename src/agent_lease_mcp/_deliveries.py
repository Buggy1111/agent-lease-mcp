"""Fronta úkolů: aktivace workerů, lease, ack, retry, cancel.

Část `Store`; rozděleno ze store.py podle rozboru Noxe (#516).
Checkpointy a zálohy jsou v `_delivery_checkpoints`, karanténa a schválení
v `_delivery_quarantine`; DeliveriesMixin zachovává společné API pro Store.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
import time
import uuid
from collections.abc import Sequence
from pathlib import Path

from ._delivery_checkpoints import DeliveryCheckpointsMixin
from ._delivery_quarantine import DeliveryQuarantineMixin
from ._store_common import (
    _check_agent,
    _same_token,
)
from .config import (
    MAX_TASK_LEASE_SECONDS,
    STALE_PEER_SECONDS,
    human_name,
)
from .hygiene import check_short, check_text, heuristic_risk, redact
from .launch_gate import launch_gate
from .models import Delivery, DeliveryState, MessageKind
from .states import (
    ACK_TRANSITIONS,
    CHECKPOINT_HOLD,
    HELD,
    QUEUED,
    RETRYABLE,
    TERMINAL,
    UNCANCELLABLE,
    sql_in,
)
from .workspace import matches as workspace_matches

# Compatibility exports remain available from the original module.
__all__ = [
    "ACK_TRANSITIONS",
    "CHECKPOINT_HOLD",
    "DEFAULT_MODE",
    "HELD",
    "MAX_TASK_LEASE_SECONDS",
    "MEMORY_MODES",
    "MODES",
    "MODE_LOCKS",
    "QUEUED",
    "RETRYABLE",
    "STALE_PEER_SECONDS",
    "TERMINAL",
    "UNCANCELLABLE",
    "DeliveriesMixin",
    "Delivery",
    "DeliveryState",
    "MessageKind",
    "Path",
    "Sequence",
    "_check_agent",
    "check_short",
    "check_text",
    "hashlib",
    "heuristic_risk",
    "hmac",
    "human_name",
    "json",
    "launch_gate",
    "redact",
    "sql_in",
    "sqlite3",
    "time",
    "uuid",
    "workspace_matches",
]

# D2 – provozní režimy (docs/AGENT_LEASE_MODULAR_SYSTEM.md).
MODES = ("basic", "intelligent", "autonomous")
DEFAULT_MODE = "intelligent"
MEMORY_MODES = ("intelligent", "autonomous")
# Michal 20. 11. autonomní režim odemkl. Přepnout smí dál jen člověk z webu (set_mode není v METHODS)
# a každá zápisová oprava dál potřebuje fix-runner.toml + lidské schválení konkrétního běhu.
MODE_LOCKS: dict[str, str] = {}

class DeliveriesMixin(DeliveryCheckpointsMixin, DeliveryQuarantineMixin):
    @staticmethod
    def _final_hashes(token: str, method: str, state: str, result: str, error: str) -> tuple[str, str]:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        payload = json.dumps([method, state, result, error], ensure_ascii=False).encode()
        return token_hash, hashlib.sha256(payload).hexdigest()

    @staticmethod
    def _same_completion(row: sqlite3.Row, hashes: tuple[str, str]) -> bool:
        token_hash, payload_hash = row["final_token_hash"], row["final_payload_hash"]
        return bool(token_hash and payload_hash and hmac.compare_digest(token_hash, hashes[0])
                    and hmac.compare_digest(payload_hash, hashes[1]))

    def worker_activation(self, agent: str, *, include_existing: bool = False) -> int:
        """Create once and return the durable lower task-id bound for a worker."""
        return self._activate("worker_activations", "worker-activate", agent, include_existing)

    # Jen tyto dvě tabulky; jméno tabulky jde do SQL, proto pevný whitelist.
    _ACTIVATION_TABLES = frozenset({"failover_activations", "worker_activations"})

    def _activate(self, table: str, action: str, agent: str, include_existing: bool) -> int:
        """Společné jádro worker/failover aktivace (Nox, rozbor #516)."""
        if table not in self._ACTIVATION_TABLES:
            raise ValueError(f"unknown activation table: {table}")
        _check_agent(agent)
        now = time.time()
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                f"SELECT after_message_id FROM {table} WHERE agent=?", (agent,)
            ).fetchone()
            if row:
                return int(row["after_message_id"])
            after = 0
            if not include_existing:
                after = int(con.execute(
                    "SELECT COALESCE(MAX(id), 0) FROM messages"
                ).fetchone()[0])
            con.execute(
                f"INSERT INTO {table}(agent, after_message_id, activated_at) VALUES(?,?,?)",
                (agent, after, now),
            )
            self._record(con, agent, action, "", f"after #{after}")
            return after

    def activation_status(self, agent: str) -> dict:
        """Return persisted safety baselines without creating or changing them."""
        _check_agent(agent)
        with self._connect() as con:
            worker = con.execute(
                "SELECT after_message_id FROM worker_activations WHERE agent=?", (agent,)
            ).fetchone()
            failover = con.execute(
                "SELECT after_message_id FROM failover_activations WHERE agent=?", (agent,)
            ).fetchone()
        return {
            "worker_after_message_id": int(worker["after_message_id"]) if worker else None,
            "failover_after_message_id": int(failover["after_message_id"]) if failover else None,
        }

    @staticmethod
    def _expire_leases(con: sqlite3.Connection, now: float, recipient: str | None = None) -> int:
        """
        Prošlé lease a termíny: `leased` → `pending` (nic nespuštěno), `started` →
        `needs_review` (nevíme, co proběhlo — nikdy tiché opakování), prošlý
        `expires_at` → `expired`. Bez `recipient` pro všechny (reconciliace brokeru).
        """
        who, args = ("", ()) if recipient is None else (" AND recipient=?", (recipient,))
        changed = con.execute(
            "UPDATE deliveries SET state='expired', lease_token=NULL, lease_until=NULL, "
            f"updated_at=? WHERE state='pending'{who} AND message_id IN "
            "(SELECT id FROM messages WHERE expires_at IS NOT NULL AND expires_at<=?)",
            (now, *args, now),
        ).rowcount
        changed += con.execute(
            "UPDATE deliveries SET state='needs_review', lease_token=NULL, lease_until=NULL, "
            "last_error='worker lease expired after start', updated_at=? "
            f"WHERE state='started'{who} AND lease_until<=?",
            (now, *args, now),
        ).rowcount
        changed += con.execute(
            "UPDATE deliveries SET state='pending', lease_token=NULL, lease_until=NULL, "
            f"updated_at=? WHERE state='leased'{who} AND lease_until<=?",
            (now, *args, now),
        ).rowcount
        return changed

    def reconcile(self) -> int:
        """
        Pravidelný úklid fronty pro VŠECHNY adresáty (volá broker sweeper).
        Dřív se prošlé lease uklízely jen v `lease_next` adresáta — agent v limitu
        tak nechal přerušený `started` viset (Nox, audit #535 bod 1).
        """
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            now = time.time()
            changed = self._expire_leases(con, now)
            self._prune(con, now)  # B1: úklid prošlých nájmů i bez nového claim
            return changed

    def lease_next(
        self, recipient: str, *, lease_seconds: int = 60, after_message_id: int = 0,
        skip_accepted: bool = False, defer_if_present: float = 0, owner: str | None = None,
        start: bool = False, workspace: Sequence[str] | None = None, worker: bool = False,
        research: bool = False,
    ) -> Delivery | None:
        """
        Atomicky převezme nejstarší připravený task pro jeden worker.

        Pro autonomní worker (bridge), který sdílí frontu s interaktivní session
        stejného jména:
        - `skip_accepted` — task, který adresát už vědomě přijal (`accept`), patří
          jemu; worker ho nesmí vzít taky (jinak by proběhl dvakrát).
        - `defer_if_present` — je-li adresát přítomný (heartbeat), nechá worker
          task tolik sekund jemu a převezme ho až potom.
        - `start=True` vydá úkol rovnou jako started; navazuje-li na checkpoint
          minulého pokusu, musí volající doložit shodný `workspace` (git HEAD,
          otisk změn), jinak úkol jde k člověku (A6 jako invariant úložiště).
        """
        if research and start:
            # D3: start výzkumu jen přes ack(started), kde se zapíše pokus a projde brána
            raise ValueError("research tasks cannot be leased as started")
        lease_seconds = max(1, min(int(lease_seconds), MAX_TASK_LEASE_SECONDS))  # APP-009
        after_message_id = max(0, int(after_message_id))
        token = uuid.uuid4().hex
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            now = time.time()  # lock wait must not shorten a new lease or revive expired tasks
            self._expire_leases(con, now, recipient)
            self._prune(con, now)  # B1: prošlý cizí nájem nesmí úkol blokovat
            # nouzové zastavení se kontroluje v TÉŽE transakci jako převzetí (A10)
            if con.execute("SELECT 1 FROM control WHERE key='paused' AND value='1'").fetchone():
                return None
            # D2: v Základním režimu bridge (`worker`) nic sám nepřebírá; interaktivní session ano
            if worker and con.execute("SELECT 1 FROM control WHERE key='mode' AND value='basic'").fetchone():
                return None
            newest = None  # None = bez odkladu
            if defer_if_present > 0:
                seen = con.execute(
                    "SELECT seen_at FROM agents WHERE agent=?", (recipient,)
                ).fetchone()
                if seen and now - seen["seen_at"] <= STALE_PEER_SECONDS:
                    newest = now - float(defer_if_present)
            # C3b: denní strop agenta – nic nového nezačne, úkoly počkají ve frontě.
            # Běžící pokus se nezabíjí; strop se uplatní až před dalším startem.
            if self._daily_over(con, recipient, now):
                return None
            rows = con.execute(
                "SELECT m.*, d.state, d.attempts, COALESCE(tm.priority, 0) AS priority "
                "FROM deliveries d "
                "JOIN messages m ON m.id=d.message_id "
                "LEFT JOIN task_metadata tm ON tm.message_id=m.id "
                "LEFT JOIN receipts r ON r.message_id=m.id AND r.recipient=d.recipient "
                "WHERE d.recipient=? AND d.state='pending' AND m.kind='task' "
                "AND m.id>? "
                "AND m.not_before<=? AND (m.expires_at IS NULL OR m.expires_at>?) "
                "AND (? IS NULL OR m.sent_at<=?) "
                "AND (? = 0 OR r.accepted_at IS NULL OR r.by_lease = 1) "
                # interaktivní session nedostane úkol převzatý jinou session (audit #535 2a)
                "AND (? IS NULL OR r.accepted_at IS NULL OR r.by_lease = 1 OR r.owner = ?) "
                # D3: výzkum převezme jen bridge s ověřeným izolovaným runnerem, nikdy běžný
                # worker ani interaktivní next_task (review #30)
                "AND (? = 1) = EXISTS (SELECT 1 FROM research_msgs rm WHERE rm.message_id=m.id) "
                "ORDER BY COALESCE(tm.priority, 0) DESC, m.id",
                (recipient, after_message_id, now, now, newest, newest, int(bool(skip_accepted)),
                 owner, owner, int(bool(research))),
            ).fetchall()
            row = None
            held = self._held(con) if rows else []  # jeden snímek pro všechny kandidáty
            for candidate in rows:
                paths = [r["path"] for r in con.execute(
                    "SELECT path FROM task_paths WHERE message_id=? ORDER BY path",
                    (candidate["id"],),
                ).fetchall()]
                # B1: cizí nájem i rozběhnutý úkol nad stejnými cestami → zatím ne.
                # Kontrola i převzetí jsou v jedné transakci, takže vyhraje jen jeden.
                if paths and self._conflicts(con, paths, recipient, task_id=candidate["id"],
                                             held=held):
                    continue
                over = self._task_over(con, candidate["id"], recipient)
                if over:
                    # C3b: úkol vyčerpal svůj strop – další pokus jen po rozhodnutí člověka
                    con.execute(
                        "UPDATE deliveries SET state='needs_review', last_error=?, updated_at=? "
                        "WHERE message_id=? AND recipient=? AND state='pending'",
                        (over, now, candidate["id"], recipient),
                    )
                    self._insert_event(con, "broker", candidate["agent"],
                                       f"Task #{candidate['id']} not started again: {over}.",
                                       candidate["id"], now)
                    continue
                risk = self._quarantined(con, candidate["id"], recipient)
                if risk:
                    # karanténa: nespustit, rovnou k člověku (všechny cesty, Nox #555/3)
                    con.execute(
                        "UPDATE deliveries SET state='needs_review', last_error=?, updated_at=? "
                        "WHERE message_id=? AND recipient=? AND state='pending'",
                        (f"quarantine: risk {risk:.0%}, not started", now, candidate["id"],
                         recipient),
                    )
                    self._insert_event(con, "broker", candidate["agent"],
                                       f"Task #{candidate['id']} held back (risk {risk:.0%}); "
                                       "not started, waiting for the human to review.",
                                       candidate["id"], now)
                    continue
                hold = self._fix_hold(con, candidate["id"], recipient)
                if hold:
                    # oprava se zápisem bez politiky nebo schválení: nespustit, k člověku (C1a)
                    con.execute(
                        "UPDATE deliveries SET state='needs_review', last_error=?, updated_at=? "
                        "WHERE message_id=? AND recipient=? AND state='pending'",
                        (hold, now, candidate["id"], recipient),
                    )
                    self._insert_event(con, "broker", candidate["agent"],
                                       f"Task #{candidate['id']} not started: {hold}.",
                                       candidate["id"], now)
                    continue
                research = self._research_hold(con, candidate["id"], recipient, starting=False)
                if research and research[0] == "wait":
                    continue
                if research:
                    # D3: výzkum mimo profil, rozpočet nebo už skončil – nespustit (§ 5, § 7)
                    con.execute(
                        "UPDATE deliveries SET state='needs_review', last_error=?, updated_at=? "
                        "WHERE message_id=? AND recipient=? AND state='pending'",
                        (research[1], now, candidate["id"], recipient),
                    )
                    self._insert_event(con, "broker", candidate["agent"],
                                       f"Task #{candidate['id']} not started: {research[1]}.",
                                       candidate["id"], now)
                    self._research_after_hold(con, candidate["id"], now)
                    continue
                if start and self._checkpoint_hold(con, candidate["id"], recipient,
                                                   candidate["attempts"] + 1, workspace,
                                                   candidate["agent"], now):
                    continue
                row = candidate
                break
            if row is None:
                return None
            # start=True (interaktivní next_task): rovnou started — kdo úkol dostane,
            # může ho začít dělat, a pád pak nesmí úkol vrátit do fronty (Nox #555/2)
            con.execute(
                "UPDATE deliveries SET state=?, attempts=attempts+1, "
                "lease_token=?, lease_until=?, updated_at=? "
                "WHERE message_id=? AND recipient=? AND state='pending'",
                ("started" if start else "leased", token, now + max(1, lease_seconds), now,
                 row["id"], recipient),
            )
            return Delivery(
                message_id=row["id"], sender=row["agent"], recipient=recipient,
                kind=MessageKind(row["kind"]), text=row["text"],
                state=DeliveryState.STARTED if start else DeliveryState.LEASED,
                attempts=row["attempts"] + 1,
                lease_token=token, lease_until=now + max(1, lease_seconds),
                reply_to=row["reply_to"],
            )

    def ack(
        self,
        message_id: int,
        recipient: str,
        state: DeliveryState | str,
        *,
        lease_token: str | None = None,
        error: str = "",
        workspace: Sequence[str] | None = None,
    ) -> bool:
        """
        Potvrdí pouze platný přechod vlastněného pracovního lease.

        Přechod do `started` u úkolu s checkpointem minulého pokusu vyžaduje shodný
        `workspace` (nebo lidské schválení); jinak úkol atomicky skončí v
        needs_review a nic se nespustí (A6, Nox #566/P1).
        """
        state_value = DeliveryState(state).value
        terminal, allowed = TERMINAL, ACK_TRANSITIONS
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                "SELECT state, lease_token, lease_until, final_token_hash, final_payload_hash "
                "FROM deliveries "
                "WHERE message_id=? AND recipient=?",
                (message_id, recipient),
            ).fetchone()
            if not row:
                return False
            current = row["state"]
            # Prošlý lease už nepatří volajícímu: nesmí ho oživit ani dokončit, i když
            # ho úklid ještě nestihl přepnout (Nox, audit #535 bod 2b).
            if (current in HELD and row["lease_until"] is not None
                    and row["lease_until"] <= time.time()):
                return False
            # Opakované potvrzení téhož finálního výsledku je bezpečně idempotentní.
            hashes = self._final_hashes(lease_token or "", "ack", state_value, "", error)
            if current in terminal and state_value == current:
                return bool(lease_token and self._same_completion(row, hashes))
            if state_value not in allowed.get(current, set()):
                return False
            # během nouzového zastavení nic nového nezačne (#550/1)
            if state_value == "started" and con.execute(
                    "SELECT 1 FROM control WHERE key='paused' AND value='1'").fetchone():
                return False
            # D2: ack(STARTED) je start bridge; v Základním režimu nic nového nezačne
            if state_value == "started" and con.execute(
                    "SELECT 1 FROM control WHERE key='mode' AND value='basic'").fetchone():
                return False
            if not _same_token(lease_token, row["lease_token"]):
                return False
            # C3b: strop dosažený mezi převzetím a startem – nespouštět (review #15, Nox).
            # Lease propadne a lease_next pak úkol podrží stejným pravidlem.
            if state_value == "started" and (self._daily_over(con, recipient, time.time())
                                             or self._task_over(con, message_id, recipient)):
                return False
            if state_value == "started":
                att = con.execute("SELECT d.attempts, m.agent, m.expires_at FROM deliveries d JOIN messages m "
                                  "ON m.id=d.message_id WHERE d.message_id=? AND d.recipient=?",
                                  (message_id, recipient)).fetchone()
                if att["expires_at"] is not None and att["expires_at"] <= time.time():
                    return False  # termín uplynul až po převzetí; lease propadne a úkol skončí jako expired
                if self._checkpoint_hold(con, message_id, recipient, att["attempts"], workspace,
                                         att["agent"], time.time(), held_state=current):
                    return False
                # C1a: politiku a schválení opravy ověřit znovu i těsně před startem;
                # mezi převzetím a startem je mohl člověk odebrat (Nox, review #13)
                hold = self._fix_hold(con, message_id, recipient, next_attempt=False)
                research = self._research_hold(con, message_id, recipient, starting=True)
                if research and research[0] == "wait":
                    return False  # jiný pokus výzkumu běží; lease propadne, úkol počká ve frontě
                hold = hold or (research[1] if research else None)
                if hold:
                    now = time.time()
                    con.execute(
                        "UPDATE deliveries SET state='needs_review', last_error=?, lease_token=NULL, "
                        "lease_until=NULL, updated_at=? WHERE message_id=? AND recipient=? AND state=?",
                        (hold, now, message_id, recipient, current),
                    )
                    self._insert_event(con, "broker", att["agent"],
                                       f"Task #{message_id} not started: {hold}.", message_id, now)
                    self._research_after_hold(con, message_id, now)
                    return False
            if state_value == "started":  # D3: start pokusu zaznamenat ve stejné transakci
                self._research_mark_start(con, message_id, recipient, time.time())
            clear_lease = state_value in terminal
            cur = con.execute(
                "UPDATE deliveries SET state=?, last_error=?, updated_at=?, "
                "final_token_hash=CASE WHEN ? THEN ? ELSE NULL END, "
                "final_payload_hash=CASE WHEN ? THEN ? ELSE NULL END, "
                "lease_token=CASE WHEN ? THEN NULL ELSE lease_token END, "
                "lease_until=CASE WHEN ? THEN NULL ELSE lease_until END "
                "WHERE message_id=? AND recipient=? AND state=?",
                (state_value, error, time.time(), clear_lease, hashes[0], clear_lease, hashes[1],
                 clear_lease, clear_lease,
                 message_id, recipient, current),
            )
        return bool(cur.rowcount)

    def complete(self, message_id: int, recipient: str, lease_token: str,
                 state: DeliveryState | str, result_text: str, *, error: str = "") -> bool:
        """
        Dokončení úkolu ATOMICKY: přechod stavu + zpráva s výsledkem v jedné transakci,
        jen s platným (neprošlým) lease tokenem. Dřív se „Done“ posílalo před `ack`
        a výsledek ack se ignoroval → po zrušení přišlo Done, pád mezi tím nechal
        rozpor (audit #535 bod 2d). Opakované volání se stejným výsledkem je no-op.
        """
        state_value = DeliveryState(state).value
        if state_value not in TERMINAL:
            raise ValueError("complete() needs a final state")
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            now = time.time()  # až po zámku (Nox #545/6)
            row = con.execute(
                "SELECT d.state, d.lease_token, d.lease_until, d.final_token_hash, "
                "d.final_payload_hash, m.agent AS sender "
                "FROM deliveries d JOIN messages m ON m.id=d.message_id "
                "WHERE d.message_id=? AND d.recipient=?", (message_id, recipient),
            ).fetchone()
            if not row:
                return False
            hashes = self._final_hashes(lease_token or "", "complete", state_value,
                                        result_text, error)
            if row["state"] == state_value and row["lease_token"] is None:
                return bool(lease_token and self._same_completion(row, hashes))
            if (row["state"] not in ACK_TRANSITIONS or not lease_token
                    or not _same_token(lease_token, row["lease_token"])
                    or (row["lease_until"] is not None and row["lease_until"] <= now)
                    or state_value not in ACK_TRANSITIONS[row["state"]]):
                return False
            con.execute(
                "UPDATE deliveries SET state=?, last_error=?, updated_at=?, "
                "final_token_hash=?, final_payload_hash=?, lease_token=NULL, "
                "lease_until=NULL WHERE message_id=? AND recipient=?",
                (state_value, error, now, hashes[0], hashes[1], message_id, recipient),
            )
            con.execute(
                "INSERT INTO messages(agent, text, sent_at, recipient, kind, reply_to) "
                "VALUES(?,?,?,?,?,?)",
                (recipient, result_text, now, row["sender"], MessageKind.RESULT.value, message_id),
            )
            self._research_on_complete(con, message_id, recipient, state_value, result_text, now)
        self._signal(row["sender"])
        self._flush_research_signals()
        return True

    # ── nouzové zastavení (fáze A10) ─────────────────────────────────────────

    def paused(self) -> dict | None:
        """Je autonomní provádění pozastavené? Vrací kdo/kdy/proč, jinak None."""
        with self._connect() as con:
            row = con.execute(
                "SELECT value, changed_by, changed_at, reason FROM control WHERE key='paused'"
            ).fetchone()
        if not row or row["value"] != "1":
            return None
        return {"by": row["changed_by"], "at": row["changed_at"], "reason": row["reason"]}

    def pause(self, by: str, reason: str = "") -> None:
        """Zapsat pauzu a potvrdit ji až po synchronizaci rozbíhaných CLI příkazů.

        Běžící workery dostanou pokyn skončit; úplný úklid potomků a volatelných
        runnerů není zaručen. Smí kdokoli — zastavení je bezpečný směr.
        """
        reason = check_short("reason", reason)
        now = time.time()
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute(
                "INSERT INTO control(key, value, changed_by, changed_at, reason) "
                "VALUES('paused','1',?,?,?) ON CONFLICT(key) DO UPDATE SET value='1', "
                "changed_by=excluded.changed_by, changed_at=excluded.changed_at, "
                "reason=excluded.reason", (by, now, reason),
            )
            self._record(con, by, "pause", "", reason)
        # Publish the pause first, then wait for any launch already in flight.
        # If a launcher is stuck, report failure instead of falsely confirming it.
        with launch_gate(self.db_path):
            if not self.paused():
                raise RuntimeError("pause was resumed before it could be confirmed")

    def resume(self, by: str, reason: str = "") -> None:
        """Obnovit provádění. NENÍ v METHODS brokeru: jen člověk (web UI / přímý přístup)."""
        reason = check_short("reason", reason)
        now = time.time()
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute(
                "INSERT INTO control(key, value, changed_by, changed_at, reason) "
                "VALUES('paused','0',?,?,?) ON CONFLICT(key) DO UPDATE SET value='0', "
                "changed_by=excluded.changed_by, changed_at=excluded.changed_at, "
                "reason=excluded.reason", (by, now, reason),
            )
            self._record(con, by, "resume", "", reason)

    # ── provozní režim (fáze D2) ─────────────────────────────────────────────

    def mode(self) -> dict:
        """Aktuální režim; bez záznamu `intelligent` = chování před D2 (bridge read-only, review, paměť)."""
        with self._connect() as con:
            row = con.execute(
                "SELECT value, changed_by, changed_at, reason FROM control WHERE key='mode'").fetchone()
        current = row["value"] if row and row["value"] in MODES else DEFAULT_MODE
        return {"mode": current, "by": row["changed_by"] if row else "", "at": row["changed_at"] if row else 0,
                "reason": row["reason"] if row else "", "locked": dict(MODE_LOCKS),
                "memory": current in MEMORY_MODES}

    def set_mode(self, by: str, mode: str, reason: str = "") -> dict:
        """Přepnout režim. NENÍ v METHODS brokeru: jen člověk z webu."""
        if mode not in MODES:
            raise ValueError(f"mode must be one of {', '.join(MODES)}")
        if mode in MODE_LOCKS:
            raise PermissionError(MODE_LOCKS[mode])
        reason = check_short("reason", reason)
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute(
                "INSERT INTO control(key, value, changed_by, changed_at, reason) VALUES('mode',?,?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, changed_by=excluded.changed_by, "
                "changed_at=excluded.changed_at, reason=excluded.reason", (mode, by, time.time(), reason))
            if mode == "basic":
                # Převzaté a nespuštěné (leased = jen bridge; interaktivní převzetí je rovnou started)
                # vrátit do fronty. Běžící práce doběhne; okamžité zastavení = nouzové zastavení.
                con.execute("UPDATE deliveries SET state='pending', lease_token=NULL, lease_until=NULL, "
                            "updated_at=? WHERE state='leased'", (time.time(),))
            self._record(con, by, "mode", "", f"{mode}: {reason}"[:500])
        if mode == "basic":
            with launch_gate(self.db_path):  # počkat, až doběhne spouštění, které už bylo v letu
                pass
        return self.mode()

    def holds(self, message_id: int, recipient: str, lease_token: str) -> bool:
        """Levná kontrola vlastnictví: platný, neprošlý lease s tímto tokenem.
        Při nouzovém zastavení vrací False → bridge běh zastaví."""
        if self.paused():
            return False
        with self._connect() as con:
            row = con.execute(
                f"SELECT lease_token FROM deliveries WHERE message_id=? AND recipient=? "
                f"AND state IN {sql_in(HELD)} AND lease_until>?",
                (message_id, recipient, time.time()),
            ).fetchone()
        return row is not None and _same_token(lease_token, row["lease_token"])

    def defer(self, message_id: int, recipient: str, lease_token: str, not_before: float,
              notice: str, *, error: str = "") -> bool:
        """
        Bezpečné odložení po limitu poskytovatele: `started`/`leased` → `pending`
        s `not_before` a zpráva odesílateli, ATOMICKY a jen s platným lease.
        Dřív `ack(FAILED)` + `retry()` zvlášť: po propadlém lease ack selhal, ale
        retry vrátil i `needs_review` úkol do fronty (Nox, review #540 bod 3).
        Volat jen pro běh bez vedlejších efektů (read-only).
        """
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            now = time.time()  # až po zámku (Nox #545/6)
            row = con.execute(
                "SELECT d.state, d.lease_token, d.lease_until, m.agent AS sender "
                "FROM deliveries d JOIN messages m ON m.id=d.message_id "
                "WHERE d.message_id=? AND d.recipient=?", (message_id, recipient),
            ).fetchone()
            if (not row or row["state"] not in HELD or not _same_token(lease_token, row["lease_token"])
                    or row["lease_until"] is None or row["lease_until"] <= now):
                return False
            con.execute(
                "UPDATE deliveries SET state='pending', lease_token=NULL, lease_until=NULL, "
                "last_error=?, updated_at=? WHERE message_id=? AND recipient=?",
                (error, now, message_id, recipient),
            )
            con.execute("UPDATE messages SET not_before=? WHERE id=?", (not_before, message_id))
            self._insert_event(con, recipient, row["sender"], notice, message_id, now)
        self._signal(row["sender"])
        return True

    def _may_manage(self, con: sqlite3.Connection, message_id: int, recipient: str,
                    actor: str | None) -> bool:
        """`actor=None` = ověřený člověk (web). Agent smí spravovat jen svoje nebo jím zadané."""
        if actor is None:
            return True
        row = con.execute("SELECT agent FROM messages WHERE id=?", (message_id,)).fetchone()
        return bool(row) and actor in (recipient, row["agent"])

    def retry(self, message_id: int, recipient: str, *, not_before: float = 0,
              actor: str | None = None) -> bool:
        """Vrátí neúspěšné doručení nebo přeplánuje pending úkol; zachová pokusy."""
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if not self._may_manage(con, message_id, recipient, actor):
                return False
            # A failed or dead-letter attempt may also have produced an effect.
            # Only a human can decide whether any terminal failure is safe to retry.
            state = con.execute("SELECT state FROM deliveries WHERE message_id=? AND recipient=?",
                                (message_id, recipient)).fetchone()
            # (jméno člověka jako `actor` nestačí — agent by ho přes broker podvrhl;
            #  člověk je jen ověřená session webu, actor=None)
            if state and state["state"] in {"needs_review", "failed", "dead_letter"} \
                    and actor is not None:
                return False
            cur = con.execute(
                "UPDATE deliveries SET state='pending', lease_token=NULL, lease_until=NULL, "
                "last_error='', updated_at=? WHERE message_id=? AND recipient=? "
                f"AND state IN {sql_in(RETRYABLE)}",
                (time.time(), message_id, recipient),
            )
            if cur.rowcount:
                con.execute(
                    "UPDATE messages SET not_before=? WHERE id=?",
                    (not_before, message_id),
                )
                if actor is None and state["state"] != "pending":
                    # Převzetí patří session, která už nemusí žít; jiná by úkol nikdy nedostala.
                    con.execute("UPDATE receipts SET accepted_at=NULL, owner=NULL "
                                "WHERE message_id=? AND recipient=? AND by_lease=0", (message_id, recipient))
        return bool(cur.rowcount)

    def release_accepted(self, message_id: int, recipient: str, accepted_at: float) -> bool:
        """
        Člověk (jen web) uvolní úkol převzatý oknem, které už neběží. `accepted_at` je převzetí,
        které viděl: novější převzetí ani mezitím spuštěný úkol se zastaralým tlačítkem nezruší.
        """
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            cur = con.execute(
                "UPDATE receipts SET accepted_at=NULL, owner=NULL "
                "WHERE message_id=? AND recipient=? AND by_lease=0 AND accepted_at=? "
                "AND EXISTS (SELECT 1 FROM deliveries d WHERE d.message_id=receipts.message_id "
                "AND d.recipient=receipts.recipient AND d.state='pending')",
                (message_id, recipient, accepted_at),
            )
        self._signal(recipient)
        return bool(cur.rowcount)

    def cancel(self, message_id: int, recipient: str, *, actor: str | None = None) -> bool:
        """Zruší nedokončené doručení; výsledek zůstane v auditu fronty."""
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if not self._may_manage(con, message_id, recipient, actor):
                return False
            cur = con.execute(
                "UPDATE deliveries SET state='cancelled', lease_token=NULL, lease_until=NULL, "
                "updated_at=? WHERE message_id=? AND recipient=? "
                f"AND state NOT IN {sql_in(UNCANCELLABLE)}",
                (time.time(), message_id, recipient),
            )
        if cur.rowcount:
            # A launcher that passed its last check may still be in flight.
            # Do not acknowledge cancellation until it has completed or failed.
            with launch_gate(self.db_path):
                pass
        return bool(cur.rowcount)

    def overdue(self, seconds: int = 120) -> list[dict]:
        """Adresované zprávy, které déle než `seconds` nikdo nepotvrdil (nebo ani neviděl)."""
        now = time.time()
        with self._connect() as con:
            rows = con.execute(
                "SELECT m.id, m.agent, m.recipient, m.kind, m.text, m.sent_at, "
                "r.seen_at, r.accepted_at FROM messages m "
                "JOIN deliveries d ON d.message_id=m.id AND d.recipient=m.recipient "
                "LEFT JOIN receipts r ON r.message_id=m.id AND r.recipient=m.recipient "
                f"WHERE m.kind IN ('chat','task','control') AND d.state IN {sql_in(QUEUED)} "
                "AND r.accepted_at IS NULL AND m.sent_at <= ? ORDER BY m.id",
                (now - seconds,),
            ).fetchall()
        return [
            {"id": r["id"], "from": r["agent"], "to": r["recipient"], "kind": r["kind"],
             "text": r["text"], "waiting_seconds": int(now - r["sent_at"]),
             "problem": "seen, not acknowledged" if r["seen_at"] else "not delivered"}
            for r in rows
        ]

    def extend_lease(self, message_id: int, recipient: str, lease_token: str,
                     lease_seconds: int = 60) -> bool:
        """Heartbeat dlouhé práce: bez něj by běžící task po vypršení lease skončil v needs_review."""
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT lease_token FROM deliveries WHERE message_id=? AND recipient=?",
                              (message_id, recipient)).fetchone()
            if not row or not _same_token(lease_token, row["lease_token"]):
                return False
            # Token checked above under the write lock; it cannot change before this UPDATE.
            cur = con.execute(
                "UPDATE deliveries SET lease_until=?, updated_at=? WHERE message_id=? "
                f"AND recipient=? AND state IN {sql_in(HELD)} "
                "AND lease_until>? "  # prošlý lease nejde oživit (audit #535 bod 2b)
                # při nouzovém zastavení se lease neprodlouží → worker zastaví (#550/1)
                "AND NOT EXISTS (SELECT 1 FROM control WHERE key='paused' AND value='1')",
                (time.time() + max(1, min(int(lease_seconds), MAX_TASK_LEASE_SECONDS)),
                 time.time(), message_id, recipient, time.time()),
            )
        return bool(cur.rowcount)

    def needs_review_list(self, limit: int = 20) -> list[dict]:
        with self._connect() as con:
            rows = con.execute(
                "SELECT m.id, m.recipient, m.text, d.last_error, d.updated_at FROM deliveries d "
                "JOIN messages m ON m.id=d.message_id WHERE d.state IN "
                "('needs_review','dead_letter','failed') ORDER BY m.id DESC LIMIT ?", (limit,),
            ).fetchall()
        return [{"id": r["id"], "to": r["recipient"], "text": r["text"],
                 "error": r["last_error"], "updated_at": r["updated_at"]} for r in rows]
