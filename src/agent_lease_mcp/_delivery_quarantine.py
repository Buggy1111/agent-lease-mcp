"""Delivery risk screening, quarantine and human approval."""

from __future__ import annotations

import hashlib
import sqlite3
import time

from .config import (
    human_name,
)
from .hygiene import check_short, heuristic_risk


class DeliveryQuarantineMixin:
    QUARANTINE_RISK = 0.7   # stejné jako jev.RISK_THRESHOLD

    def _quarantined(self, con: sqlite3.Connection, message_id: int, recipient: str,
                     *, next_attempt: bool = True) -> float:
        """
        Riziko úkolu, pokud je v karanténě a NENÍ schválený pro tento pokus; jinak 0.
        Riziko = max(uložený screening, deterministická heuristika); zprávy člověka
        a brokeru se neposuzují. Sdílí lease_next i accept (Nox #555/3).
        """
        row = con.execute(
            "SELECT m.agent, m.text, m.kind, d.attempts, s.risk, s.approved_hash, "
            "s.approved_recipient, s.approved_attempt FROM messages m "
            "JOIN deliveries d ON d.message_id=m.id AND d.recipient=? "
            "LEFT JOIN screens s ON s.message_id=m.id WHERE m.id=?",
            (recipient, message_id),
        ).fetchone()
        if not row or row["agent"] in (human_name(self.db_path), "broker"):
            return 0.0
        risk = max(float(row["risk"] or 0.0), heuristic_risk(row["text"]))
        if risk < self.QUARANTINE_RISK:
            return 0.0
        attempt = row["attempts"] + (1 if next_attempt else 0)
        if (row["approved_hash"] == self._text_hash(row["text"], row["kind"])
                and row["approved_recipient"] == recipient
                and attempt == (row["approved_attempt"] or 0) + 1):
            return 0.0
        return risk


    @staticmethod
    def _text_hash(text: str, kind: str = "task") -> str:
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        # A chat read approval cannot authorize a task; existing task hashes stay valid.
        return "chat:" + digest if kind == "chat" else digest

    def quarantine_approved(self, message_id: int, recipient: str, text: str) -> bool:
        """
        Schválil člověk právě tento text a adresáta? Chat jen ke čtení, dokud čeká;
        úkol na jeden běh: pokus musí být první po schválení.
        """
        with self._connect() as con:
            row = con.execute(
                "SELECT s.approved_hash, s.approved_recipient, s.approved_attempt, d.attempts, "
                "d.state, m.kind, m.text, m.expires_at "
                "FROM screens s JOIN deliveries d ON d.message_id=s.message_id AND d.recipient=? "
                "JOIN messages m ON m.id=s.message_id AND m.recipient=d.recipient "
                "WHERE s.message_id=? AND s.approved_at IS NOT NULL",
                (recipient, message_id),
            ).fetchone()
        return (bool(row) and row["approved_recipient"] == recipient
                and row["text"] == text
                and row["approved_hash"] == self._text_hash(text, row["kind"])
                and ((row["kind"] == "task"
                      and row["attempts"] == (row["approved_attempt"] or 0) + 1)
                     or (row["kind"] == "chat" and row["state"] == "pending"
                         and (row["expires_at"] is None or row["expires_at"] > time.time())
                         and row["attempts"] == row["approved_attempt"])))

    def approve_quarantine(self, message_id: int, recipient: str, approver: str,
                           reason: str) -> bool:
        """
        LIDSKÉ schválení čtení chatu nebo jednoho pokusu zadrženého úkolu (Nox #540/6).
        Chat musí být nevypršený a pending. Úkol se kvůli karanténě NESPUSTIL
        (`needs_review` s chybou „quarantine“), nejde o nejistý rozběhnutý běh.
        Schválení je vázané na přesný text, typ
        (hash) a auditované. Není v METHODS brokeru: agent si ho dát nemůže, volá ho
        jen web UI s ověřenou lidskou session.
        """
        reason = check_short("reason", reason.strip()) or "approved"
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            now = time.time()  # až po zámku (Nox #545/6)
            row = con.execute(
                "SELECT d.state, d.last_error, d.attempts, m.text, m.kind, m.expires_at FROM deliveries d "
                "JOIN messages m ON m.id=d.message_id WHERE d.message_id=? AND d.recipient=?",
                (message_id, recipient),
            ).fetchone()
            held_task = (row and row["kind"] == "task" and row["state"] == "needs_review"
                         and (row["last_error"] or "").startswith("quarantine"))
            held_chat = (row and row["kind"] == "chat" and row["state"] == "pending"
                         and (row["expires_at"] is None or row["expires_at"] > now)
                         and self._quarantined(con, message_id, recipient))
            if not (held_task or held_chat):
                return False
            # řádek screeningu nemusí existovat (karanténa z heuristiky v lease_next)
            con.execute(
                "INSERT INTO screens(message_id, risk, actionable, at, approved_by, approved_at, "
                "approved_hash, approved_reason, approved_recipient, approved_attempt) "
                "VALUES(?,?,NULL,?,?,?,?,?,?,?) ON CONFLICT(message_id) DO UPDATE SET "
                "approved_by=excluded.approved_by, approved_at=excluded.approved_at, "
                "approved_hash=excluded.approved_hash, approved_reason=excluded.approved_reason, "
                "approved_recipient=excluded.approved_recipient, "
                "approved_attempt=excluded.approved_attempt",
                (message_id, heuristic_risk(row["text"]), now, approver, now,
                 self._text_hash(row["text"], row["kind"]), reason, recipient, row["attempts"]),
            )
            con.execute(
                "UPDATE deliveries SET state='pending', lease_token=NULL, lease_until=NULL, "
                "last_error='', updated_at=? WHERE message_id=? AND recipient=?",
                (now, message_id, recipient),
            )
            self._record(con, approver, "approve-quarantine", "", f"#{message_id}: {reason}")
            if held_chat:
                # The hook cursor may already be past the masked original; notify without quoting it.
                self._insert_event(con, "broker", recipient,
                    f"The human approved reading message #{message_id}. "
                    f"Read it with inbox since_id={message_id - 1}, limit=1. "
                    "This permits reading, not starting tasks or changing permissions.", message_id, now)
        self._signal(recipient)
        return True


    def get_screen(self, message_id: int) -> dict | None:
        with self._connect() as con:
            row = con.execute("SELECT risk, actionable FROM screens WHERE message_id=?",
                              (message_id,)).fetchone()
        return {"risk": float(row["risk"]), "actionable": row["actionable"]} if row else None

    def set_screen(self, message_id: int, risk: float, actionable: float | None = None) -> None:
        """
        Uloží výsledek screeningu. Riziko jde jen NAHORU a nikdy pod deterministickou
        heuristiku textu: agent přes broker nesmí karanténu „vypnout“ zápisem risk=0
        (Nox #545/3). Schválení zůstává jen lidské (approve_quarantine).
        """
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT text FROM messages WHERE id=?", (message_id,)).fetchone()
            floor = heuristic_risk(row["text"]) if row else 0.0
            prev = con.execute("SELECT risk FROM screens WHERE message_id=?",
                               (message_id,)).fetchone()
            risk = max(float(risk), floor, float(prev["risk"]) if prev else 0.0)
            con.execute(
                "INSERT INTO screens(message_id, risk, actionable, at) VALUES(?,?,?,?) "
                "ON CONFLICT(message_id) DO UPDATE SET risk=excluded.risk, "
                "actionable=excluded.actionable, at=excluded.at",
                (message_id, risk, actionable, time.time()),
            )
