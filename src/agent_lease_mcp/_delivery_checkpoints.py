"""Checkpoint holds, human resume approvals and verified database backups."""

from __future__ import annotations

import sqlite3
import time
import uuid
from collections.abc import Sequence
from pathlib import Path

from ._store_common import _same_token
from .hygiene import check_short, check_text, redact
from .states import (
    CHECKPOINT_HOLD,
)
from .workspace import matches as workspace_matches


class DeliveryCheckpointsMixin:
    # ── checkpoint (fáze A6) ─────────────────────────────────────────────────

    def _checkpoint_hold(self, con: sqlite3.Connection, message_id: int, recipient: str,
                         attempt: int, workspace: Sequence[str] | None, sender: str,
                         now: float, *, held_state: str = "pending") -> bool:
        """
        Smí pokus `attempt` začít? Má-li úkol checkpoint z dřívějšího pokusu, start
        projde jen se shodným otiskem pracovní kopie, nebo s lidským schválením právě
        pro tento pokus. Jinak úkol v téže transakci přejde do needs_review (žádný
        token, žádný start) a vrátí True.
        """
        cp = con.execute(
            "SELECT attempt, git_head, dirty, resume_approved_at, resume_approved_attempt "
            "FROM checkpoints WHERE message_id=? AND recipient=?", (message_id, recipient),
        ).fetchone()
        if not cp or cp["attempt"] >= attempt:
            return False
        if cp["resume_approved_at"] is not None and attempt == (cp["resume_approved_attempt"] or 0) + 1:
            return False
        ws = list(workspace) if workspace is not None else []
        if len(ws) == 2 and workspace_matches(dict(cp), str(ws[0]), str(ws[1])):
            return False
        con.execute(
            "UPDATE deliveries SET state='needs_review', last_error=?, updated_at=?, "
            "lease_token=NULL, lease_until=NULL "
            "WHERE message_id=? AND recipient=? AND state=?",
            (CHECKPOINT_HOLD, now, message_id, recipient, held_state),
        )
        self._insert_event(con, "broker", sender,
                           f"Task #{message_id} not started: the workspace changed since the "
                           f"checkpoint of attempt {cp['attempt']} (or cannot be verified). "
                           "Restore it and retry, or approve resuming in the web UI.",
                           message_id, now)
        return True

    def checkpoint(self, message_id: int, recipient: str, lease_token: str, step_done: str,
                   next_step: str = "", git_head: str = "", dirty: str = "",
                   evidence: str = "") -> bool:
        """
        Uloží postup úkolu. Jen vlastník platného lease ve stavu started (cizí/starý
        token ani dosud nespuštěný pokus nepřepíše otisk minulého pokusu, Nox #566/P1).
        """
        for label, value in (("step_done", step_done), ("next_step", next_step),
                             ("evidence", evidence)):
            check_short(label, value) if label != "evidence" else check_text(value)
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            now = time.time()  # až po zámku (Nox #545/6)
            row = con.execute(
                "SELECT attempts, lease_token FROM deliveries WHERE message_id=? AND recipient=? "
                "AND state='started' AND lease_until>?",
                (message_id, recipient, now),
            ).fetchone()
            if not row or not _same_token(lease_token, row["lease_token"]):
                return False
            con.execute(
                "INSERT INTO checkpoints(message_id, recipient, attempt, step_done, next_step, "
                "git_head, dirty, evidence, updated_at) VALUES(?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(message_id, recipient) DO UPDATE SET attempt=excluded.attempt, "
                "step_done=excluded.step_done, next_step=excluded.next_step, "
                "git_head=excluded.git_head, dirty=excluded.dirty, evidence=excluded.evidence, "
                "updated_at=excluded.updated_at",
                (message_id, recipient, row["attempts"], redact(step_done), redact(next_step),
                 git_head, dirty, redact(evidence), now),
            )
        return True

    def get_checkpoint(self, message_id: int, recipient: str) -> dict | None:
        with self._connect() as con:
            row = con.execute(
                "SELECT * FROM checkpoints WHERE message_id=? AND recipient=?",
                (message_id, recipient),
            ).fetchone()
        return dict(row) if row else None

    # ── ověřená záloha databáze (náhrada za opravenou SQLite, fáze A8) ────────

    def backup(self, directory: Path | None = None, keep: int = 7) -> dict:
        """
        Konzistentní kopie DB přes SQLite backup API + `integrity_check`. Nasazená
        SQLite 3.50.4 má známou chybu WAL-reset a opravená verze zatím není pro
        Python k dispozici; ověřená denní záloha dává cestu zpět po poškození.
        """
        directory = directory or (self.db_path.parent / "backups")
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{uuid.uuid4().hex[:6]}"
        tmp = directory / f".room-{stamp}.tmp"
        target = directory / f"room-{stamp}.db"
        with self._connect() as con:
            ok = self._integrity(con)
            dst = sqlite3.connect(tmp)
            try:
                con.backup(dst)
                copy_ok = self._integrity(dst)
            finally:
                dst.close()
        tmp.chmod(0o600)
        if ok != "ok" or copy_ok != "ok":
            # neplatná kopie se nezveřejní a nevytlačí poslední platné (#550/7)
            bad = directory / f"invalid-{stamp}.db"
            tmp.rename(bad)
            return {"path": str(bad), "integrity": ok, "backup_integrity": copy_ok}
        tmp.rename(target)                     # atomické zveřejnění
        # Jedna (nejnovější) záloha na den, `keep` dní. Počítat soubory nestačí:
        # sedm restartů brokeru za den by smazalo všechny starší dny.
        newest_per_day: dict[str, Path] = {}
        # jméno = room-YYYYMMDD-HHMMSS-<náhodný hex>; ve stejné sekundě rozhoduje
        # náhoda, proto právě zapsaná záloha jde mezi stejnými časy vždy poslední.
        for path in sorted(directory.glob("room-*.db"), key=lambda p: (p.name[5:20], p == target)):
            if (old := newest_per_day.get(path.name[5:13])) is not None:
                old.unlink(missing_ok=True)
            newest_per_day[path.name[5:13]] = path
        for day in sorted(newest_per_day)[:-keep]:
            newest_per_day[day].unlink(missing_ok=True)
        return {"path": str(target), "integrity": ok, "backup_integrity": copy_ok}

    def last_backup_at(self) -> float:
        """Čas poslední platné zálohy (0, když žádná není) — broker po restartu nezálohuje znovu."""
        try:
            return max((p.stat().st_mtime for p in (self.db_path.parent / "backups").glob("room-*.db")),
                       default=0.0)
        except OSError:
            return 0.0

    @staticmethod
    def _integrity(con: sqlite3.Connection) -> str:
        return con.execute("PRAGMA integrity_check").fetchone()[0]

    def backup_now(self) -> dict:
        """Záloha bez parametrů pro broker: pevný adresář a rotace (cesta nejde podstrčit)."""
        return self.backup()


    def approve_checkpoint_resume(self, message_id: int, recipient: str, approver: str,
                                  reason: str) -> bool:
        """
        LIDSKÉ schválení jednoho pokusu, který naváže na checkpoint, ačkoli se
        pracovní kopie od něj změnila nebo ji nejde ověřit (A6, přísný režim).
        Jen úkol zadržený právě touto kontrolou (nespustil se). Není v METHODS
        brokeru: agent si ho dát nemůže, volá ho jen web UI s lidskou session.
        """
        reason = check_short("reason", reason.strip()) or "approved"
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            now = time.time()
            row = con.execute(
                "SELECT d.state, d.last_error, d.attempts FROM deliveries d "
                "JOIN checkpoints c ON c.message_id=d.message_id AND c.recipient=d.recipient "
                "WHERE d.message_id=? AND d.recipient=?",
                (message_id, recipient),
            ).fetchone()
            if (not row or row["state"] != "needs_review"
                    or not (row["last_error"] or "").startswith("checkpoint:")):
                return False
            con.execute(
                "UPDATE checkpoints SET resume_approved_by=?, resume_approved_at=?, "
                "resume_approved_attempt=? WHERE message_id=? AND recipient=?",
                (approver, now, row["attempts"], message_id, recipient),
            )
            con.execute(
                "UPDATE deliveries SET state='pending', lease_token=NULL, lease_until=NULL, "
                "last_error='', updated_at=? WHERE message_id=? AND recipient=?",
                (now, message_id, recipient),
            )
            self._record(con, approver, "approve-checkpoint-resume", "",
                         f"#{message_id}: {reason}")
        self._signal(recipient)
        return True

    def checkpoint_resume_approved(self, message_id: int, recipient: str) -> bool:
        """Platí jen pro pokus bezprostředně po schválení (jednorázové)."""
        with self._connect() as con:
            row = con.execute(
                "SELECT c.resume_approved_attempt, d.attempts FROM checkpoints c "
                "JOIN deliveries d ON d.message_id=c.message_id AND d.recipient=c.recipient "
                "WHERE c.message_id=? AND c.recipient=? AND c.resume_approved_at IS NOT NULL",
                (message_id, recipient),
            ).fetchone()
        return bool(row) and row["attempts"] == (row["resume_approved_attempt"] or 0) + 1

