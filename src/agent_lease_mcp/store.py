"""
Perzistence. Jen SQLite — pravidla jsou v `policy.py`, slovník v `models.py`.

Proč SQLite a ne paměť: každý MCP klient (Claude Code, Codex) si spouští VLASTNÍ
proces serveru přes stdio. Sdílené tedy nemůže být nic v paměti — jediné společné
místo je soubor na disku.

Proč tu není abstraktní úložiště: jedno je, druhé v dohledu není. `Store` je
jedna fasáda se stálým veřejným API (volá ho broker podle `METHODS`); metody
jsou podle oblastí v mixinech: `_claims` (nájmy), `_messaging` (zprávy a příjmy),
`_availability` (přítomnost, limity, failover), `_deliveries` (fronta úkolů),
`_reviews` (review jako stavový automat).
Tady zůstává schéma, migrace, připojení, audit a retence.
"""

from __future__ import annotations

import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from ._availability import AvailabilityMixin
from ._claims import ClaimsMixin
from ._coordinator import SCHEMA as COORDINATOR_SCHEMA
from ._coordinator import CoordinatorMixin
from ._coordinator_dispatch import SCHEMA as COORD_DISPATCH_SCHEMA
from ._coordinator_dispatch import CoordinatorDispatchMixin
from ._deliveries import DeliveriesMixin
from ._fix_tasks import SCHEMA as FIX_SCHEMA
from ._fix_tasks import FixLoopMixin, FixTasksMixin
from ._knowledge import KNOWLEDGE_SCHEMA, KnowledgeMixin
from ._messaging import MessagingMixin
from ._quality_queue import QualityQueueMixin
from ._quality_runs import QualityRunsMixin
from ._research import SCHEMA as RESEARCH_SCHEMA
from ._research import ResearchMixin
from ._reviews import ReviewsMixin
from ._store_common import (
    BRIDGE_ACCEPT_NOTE,
    _limit,
)
from ._usage import SCHEMA as USAGE_SCHEMA
from ._usage import UsageMixin
from .config import (
    Settings,
)
from .policy import normalize_path
from .states import (
    UNFINISHED_TASK,
    sql_in,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS claims (
    path        TEXT PRIMARY KEY,
    agent       TEXT NOT NULL,
    purpose     TEXT NOT NULL DEFAULT '',
    claimed_at  REAL NOT NULL,
    expires_at  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS agents (
    agent      TEXT PRIMARY KEY,
    status     TEXT NOT NULL DEFAULT '',
    cwd        TEXT NOT NULL DEFAULT '',
    seen_at    REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    agent    TEXT NOT NULL,
    text     TEXT NOT NULL,
    sent_at  REAL NOT NULL,
    recipient TEXT NOT NULL DEFAULT '*',
    kind      TEXT NOT NULL DEFAULT 'broadcast',
    project   TEXT NOT NULL DEFAULT '',
    not_before REAL NOT NULL DEFAULT 0,
    expires_at REAL,
    dedupe_key TEXT,
    reply_to  INTEGER REFERENCES messages(id)
);

CREATE TABLE IF NOT EXISTS deliveries (
    message_id  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    recipient   TEXT NOT NULL,
    state       TEXT NOT NULL DEFAULT 'pending',
    attempts    INTEGER NOT NULL DEFAULT 0,
    lease_token TEXT,
    lease_until REAL,
    final_token_hash TEXT,
    final_payload_hash TEXT,
    last_error  TEXT NOT NULL DEFAULT '',
    updated_at  REAL NOT NULL,
    PRIMARY KEY(message_id, recipient)
);

CREATE INDEX IF NOT EXISTS idx_deliveries_queue
ON deliveries(recipient, state, message_id);

-- Volitelný explicitní workset a priorita tasku. Cesty se nikdy nehádají z
-- textu; bez deklarace se zachová původní FIFO chování.
CREATE TABLE IF NOT EXISTS task_metadata (
    message_id INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
    priority   INTEGER NOT NULL DEFAULT 0 CHECK(priority BETWEEN -100 AND 100)
);

CREATE TABLE IF NOT EXISTS task_paths (
    message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    path       TEXT NOT NULL,
    PRIMARY KEY(message_id, path)
);

CREATE INDEX IF NOT EXISTS idx_task_priority ON task_metadata(priority, message_id);

-- Potvrzení příjmu. `seen_at` píše automaticky hook ve chvíli, kdy zprávu vloží
-- do kontextu agenta (nelze zapomenout); `accepted_at` je vědomé „beru, dělám X"
-- od agenta samotného. Odesílatel tak vždy ví, jestli zpráva dorazila a jestli ji
-- někdo převzal — nemusí se ptát.
CREATE TABLE IF NOT EXISTS receipts (
    message_id  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    recipient   TEXT NOT NULL,
    seen_at     REAL,
    accepted_at REAL,
    note        TEXT NOT NULL DEFAULT '',
    PRIMARY KEY(message_id, recipient)
);

-- Výsledky screeningu vzkazů (Jev): cache, ať se jedna zpráva neposuzuje dvakrát.
CREATE TABLE IF NOT EXISTS screens (
    message_id INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
    risk       REAL NOT NULL,
    actionable REAL,
    at         REAL NOT NULL
);

-- Vyčerpané limity agentů (kvóta poskytovatele). Dokud `until` neuplyne, agent
-- se nepočítá jako dostupný a jeho nepřevzaté úkoly se přesouvají na náhradu.
CREATE TABLE IF NOT EXISTS limits (
    agent  TEXT PRIMARY KEY,
    until  REAL NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    at     REAL NOT NULL
);

-- Poslední typovaný signál přímo od poskytovatele. `unknown` je samostatný stav:
-- nesmí se zaměnit za obnovenou dostupnost ani za prokázaný limit.
CREATE TABLE IF NOT EXISTS provider_states (
    agent       TEXT PRIMARY KEY,
    state       TEXT NOT NULL CHECK(state IN ('available', 'limited', 'unknown')),
    source      TEXT NOT NULL,
    observed_at REAL NOT NULL,
    resets_at   REAL,
    reason      TEXT NOT NULL DEFAULT ''
);

-- Co už šlo na Telegram/notifikace, ať se nic neposílá dvakrát.
CREATE TABLE IF NOT EXISTS notified (
    key TEXT PRIMARY KEY,
    at  REAL NOT NULL
);

-- Audit: kdo, kdy, na co sáhl a jak to dopadlo.
-- Celý projekt vznikl proto, že po kolizi nešlo zpětně zjistit, kdo co kdy
-- editoval. Koordinace bez záznamu rozhodnutí by tu otázku nezodpověděla ani teď.
CREATE TABLE IF NOT EXISTS audit (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    at       REAL NOT NULL,
    agent    TEXT NOT NULL,
    action   TEXT NOT NULL,
    path     TEXT NOT NULL DEFAULT '',
    detail   TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_audit_at ON audit(at);

-- Kam až má který agent doručené vzkazy. Bez toho by se při každém promptu
-- injektovaly pořád stejné zprávy dokola.
CREATE TABLE IF NOT EXISTS cursors (
    agent      TEXT PRIMARY KEY,
    last_msg   INTEGER NOT NULL DEFAULT 0
);

-- Bezpečný bod prvního spuštění autonomního workeru. Staré tasky mohly být
-- ručně přijaté nebo už dávno překonané; nový worker je nesmí po instalaci
-- hromadně spustit. Hodnota je trvalá, takže restart naopak neztratí tasky,
-- které dorazily během výpadku workeru.
CREATE TABLE IF NOT EXISTS worker_activations (
    agent             TEXT PRIMARY KEY,
    after_message_id  INTEGER NOT NULL,
    activated_at      REAL NOT NULL
);

-- Stejná pojistka pro první zapnutí failoveru. Bez explicitní aktivace zůstává
-- staré chování kvůli zpětné kompatibilitě; instalační postup nastaví hranici
-- před zapnutím řetězců, aby nerozeslal historický backlog.
-- Globální řízení: `paused` = nouzové zastavení autonomního provádění (fáze A10).
CREATE TABLE IF NOT EXISTS control (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    changed_by TEXT NOT NULL,
    changed_at REAL NOT NULL,
    reason     TEXT NOT NULL DEFAULT ''
);

-- Checkpoint rozpracovaného úkolu (fáze A6): kam se došlo, co dál a v jakém stavu
-- byla pracovní kopie. Obnova nejdřív ověří shodu, jinak člověk.
CREATE TABLE IF NOT EXISTS checkpoints (
    message_id  INTEGER NOT NULL,
    recipient   TEXT NOT NULL,
    attempt     INTEGER NOT NULL,
    step_done   TEXT NOT NULL,
    next_step   TEXT NOT NULL DEFAULT '',
    git_head    TEXT NOT NULL DEFAULT '',
    dirty       TEXT NOT NULL DEFAULT '',
    evidence    TEXT NOT NULL DEFAULT '',
    updated_at  REAL NOT NULL,
    PRIMARY KEY(message_id, recipient)
);

CREATE TABLE IF NOT EXISTS failover_activations (
    agent             TEXT PRIMARY KEY,
    after_message_id  INTEGER NOT NULL,
    activated_at      REAL NOT NULL
);

-- Review jako stavový automat (B3) se stropem opravných kol (B4), viz _reviews.py.
-- Retence ho nemaže: je to záznam rozhodnutí, ne zpráva.
CREATE TABLE IF NOT EXISTS reviews (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    repo            TEXT NOT NULL,
    topic           TEXT NOT NULL,
    author          TEXT NOT NULL,
    reviewer        TEXT NOT NULL DEFAULT '',
    state           TEXT NOT NULL,
    base_commit     TEXT NOT NULL DEFAULT '',
    head_commit     TEXT NOT NULL DEFAULT '',
    fix_cycles      INTEGER NOT NULL DEFAULT 0,
    max_fix_cycles  INTEGER NOT NULL,
    verdict         TEXT,
    verdict_by      TEXT,
    verdict_commit  TEXT,
    verdict_note    TEXT,
    verdict_at      REAL,
    created_at      REAL NOT NULL,
    updated_at      REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reviews_topic ON reviews(repo, topic, state);

CREATE TABLE IF NOT EXISTS review_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    review_id   INTEGER NOT NULL REFERENCES reviews(id),
    at          REAL NOT NULL,
    actor       TEXT NOT NULL,
    event       TEXT NOT NULL,
    from_state  TEXT NOT NULL DEFAULT '',
    to_state    TEXT NOT NULL DEFAULT '',
    commit_sha  TEXT NOT NULL DEFAULT '',
    note        TEXT NOT NULL DEFAULT ''
);

-- Internal runner observations; clients have only the read methods.
-- No raw command/output, submitted verdict, or inspection masquerading as a run.
CREATE TABLE IF NOT EXISTS quality_runs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    execution_id    TEXT NOT NULL UNIQUE,
    repository      TEXT NOT NULL,
    commit_sha      TEXT NOT NULL,
    recorded_at     REAL NOT NULL,
    evidence_sha256 TEXT NOT NULL,
    evidence_json   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_quality_repository ON quality_runs(repository, id DESC);
CREATE TABLE IF NOT EXISTS quality_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_key TEXT NOT NULL UNIQUE,
    agent TEXT NOT NULL,
    repository TEXT NOT NULL,
    commit_sha TEXT NOT NULL,
    base_commit TEXT NOT NULL,
    policy_sha256 TEXT NOT NULL,
    state TEXT NOT NULL,
    run_id INTEGER REFERENCES quality_runs(id),
    detail TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS quality_policy_approvals (
    run_id INTEGER PRIMARY KEY REFERENCES quality_runs(id),
    approved_by TEXT NOT NULL,
    approved_at REAL NOT NULL,
    reason TEXT NOT NULL
);
"""


class Store(ClaimsMixin, MessagingMixin, AvailabilityMixin, DeliveriesMixin, ReviewsMixin,
            QualityRunsMixin, QualityQueueMixin, KnowledgeMixin, UsageMixin, FixTasksMixin, FixLoopMixin,
            ResearchMixin, CoordinatorMixin, CoordinatorDispatchMixin):
    def __init__(self, db_path: Path | None = None, *, settings: Settings | None = None) -> None:
        """
        `db_path` je poziční schválně — to je to, co chce volající z testu i
        z nástroje. `settings` je keyword-only, aby nešlo omylem předat cestu
        tam, kde se čeká nastavení (což se mi při refaktoru stalo).
        """
        self.settings = settings or Settings.from_env()
        self.db_path = db_path or self.settings.db_path
        # APP-001: DB, WAL i SHM dědí režim hlavního souboru, takže ho vytvoříme
        # jako 0600 dřív, než ho SQLite otevře s výchozím umaskem. Adresář
        # zakládáme 0700; existujícímu cizímu adresáři práva neměníme.
        parent = self.db_path.parent
        created = not parent.exists()
        parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if created or parent == Path.home() / ".agent-lease":
            os.chmod(parent, 0o700)  # mkdir mode neplatí pro existující adresář
        if not self.db_path.exists():
            os.close(os.open(self.db_path, os.O_WRONLY | os.O_CREAT, 0o600))
        for suffix in ("", "-wal", "-shm"):  # dorovnat i starší instalace
            candidate = Path(f"{self.db_path}{suffix}")
            if candidate.exists() and candidate.stat().st_mode & 0o077:
                os.chmod(candidate, 0o600)
        with self._connect() as con:
            con.executescript(SCHEMA)
            con.executescript(KNOWLEDGE_SCHEMA)
            con.executescript(USAGE_SCHEMA)
            con.executescript(FIX_SCHEMA)
            con.executescript(RESEARCH_SCHEMA)
            con.executescript(COORDINATOR_SCHEMA)
            con.executescript(COORD_DISPATCH_SCHEMA)
            # Migrace = PRAGMA + ALTER. Souběžné Store() by jinak oba viděli chybějící
            # sloupec a druhý ALTER by spadl (duplicate column). Zámek až po
            # executescript, ten otevřenou transakci sám commitne.
            con.execute("BEGIN IMMEDIATE")
            self._migrate_messages(con)
            self._migrate_receipts(con)
            self._migrate_screens(con)
            self._migrate_deliveries(con)
            self._migrate_checkpoints(con)
            self._migrate_reviews(con)
            self._migrate_claims(con)
            self._migrate_usage(con)
            self._migrate_research(con)
        if self.settings.retention_days > 0:
            self.prune()  # retence běží sama (APP-012), ne až když si někdo vzpomene

    @staticmethod
    def _migrate_research(con: sqlite3.Connection) -> None:
        """Výzkum nad kopií repozitáře a zvolený model (20. 11.)."""
        columns = {row["name"] for row in con.execute("PRAGMA table_info(research)")}
        for name in ("repo", "repo_commit", "model"):
            if name not in columns:
                con.execute(f"ALTER TABLE research ADD COLUMN {name} TEXT")

    @staticmethod
    def _migrate_claims(con: sqlite3.Connection) -> None:
        """Session, která si nájem vzala automaticky při editaci (Stop vrací jen ty její)."""
        if "session" not in {row["name"] for row in con.execute("PRAGMA table_info(claims)")}:
            con.execute("ALTER TABLE claims ADD COLUMN session TEXT")

    @staticmethod
    def _migrate_deliveries(con: sqlite3.Connection) -> None:
        columns = {row["name"] for row in con.execute("PRAGMA table_info(deliveries)")}
        for name in ("final_token_hash", "final_payload_hash"):
            if name not in columns:
                con.execute(f"ALTER TABLE deliveries ADD COLUMN {name} TEXT")

    @staticmethod
    def _migrate_reviews(con: sqlite3.Connection) -> None:
        """B6: výsledek kontroly tajných údajů a bezpečnostní verdikt recenzenta."""
        columns = {row["name"] for row in con.execute("PRAGMA table_info(reviews)")}
        for name, decl in (("scan_commit", "TEXT"), ("scan_findings", "TEXT"),
                           ("security", "TEXT"), ("security_by", "TEXT")):
            if name not in columns:
                con.execute(f"ALTER TABLE reviews ADD COLUMN {name} {decl}")

    @staticmethod
    def _migrate_checkpoints(con: sqlite3.Connection) -> None:
        """A6: lidské schválení navázání na checkpoint přes změněnou pracovní kopii."""
        columns = {row["name"] for row in con.execute("PRAGMA table_info(checkpoints)")}
        for name, decl in (("resume_approved_by", "TEXT"), ("resume_approved_at", "REAL"),
                           ("resume_approved_attempt", "INTEGER")):
            if name not in columns:
                con.execute(f"ALTER TABLE checkpoints ADD COLUMN {name} {decl}")

    @staticmethod
    def _migrate_receipts(con: sqlite3.Connection) -> None:
        """`by_lease` = převzal to worker s lease tokenem (bridge), ne interaktivní session."""
        columns = {row["name"] for row in con.execute("PRAGMA table_info(receipts)")}
        if "by_lease" not in columns:
            con.execute("ALTER TABLE receipts ADD COLUMN by_lease INTEGER NOT NULL DEFAULT 0")
            # Starší bridge přijímal úkoly bez by_lease. Bez backfillu by takový úkol po
            # retry vypadal jako převzatý interaktivně a bridge by ho navždy přeskočil.
            con.execute(
                "UPDATE receipts SET by_lease=1 WHERE accepted_at IS NOT NULL AND note=? "
                "AND EXISTS (SELECT 1 FROM deliveries d WHERE d.message_id=receipts.message_id "
                "AND d.recipient=receipts.recipient AND d.attempts>0)",
                (BRIDGE_ACCEPT_NOTE,),
            )

        # `owner` = která interaktivní session (proces MCP serveru) úkol převzala.
        # Dvě session stejného jména si tak jeden úkol nevezmou obě (audit #535 bod 2a).
        if "owner" not in columns:
            con.execute("ALTER TABLE receipts ADD COLUMN owner TEXT")

    @staticmethod
    def _migrate_screens(con: sqlite3.Connection) -> None:
        """Lidské schválení karantény: kdo, kdy, proč a na jaký přesný text."""
        columns = {row["name"] for row in con.execute("PRAGMA table_info(screens)")}
        for name, decl in (("approved_by", "TEXT"), ("approved_at", "REAL"),
                           ("approved_hash", "TEXT"), ("approved_reason", "TEXT"),
                           ("approved_recipient", "TEXT"), ("approved_attempt", "INTEGER")):
            if name not in columns:
                con.execute(f"ALTER TABLE screens ADD COLUMN {name} {decl}")

    @staticmethod
    def _migrate_messages(con: sqlite3.Connection) -> None:
        """Rozšíří databáze z původní broadcast-only verze bez ztráty historie."""
        columns = {row["name"] for row in con.execute("PRAGMA table_info(messages)")}
        additions = {
            "recipient": "TEXT NOT NULL DEFAULT '*'",
            "kind": "TEXT NOT NULL DEFAULT 'broadcast'",
            "project": "TEXT NOT NULL DEFAULT ''",
            "not_before": "REAL NOT NULL DEFAULT 0",
            "expires_at": "REAL",
            "dedupe_key": "TEXT",
            "reply_to": "INTEGER REFERENCES messages(id)",
        }
        for name, declaration in additions.items():
            if name not in columns:
                con.execute(f"ALTER TABLE messages ADD COLUMN {name} {declaration}")
        con.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_messages_dedupe "
            "ON messages(agent, dedupe_key) WHERE dedupe_key IS NOT NULL"
        )
        con.execute("PRAGMA user_version=1")

    @contextmanager
    def _connect(self):
        # check_same_thread=False: fastmcp obsluhuje nástroje z různých vláken,
        # spojení otevíráme na každou operaci znovu.
        con = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False)
        con.row_factory = sqlite3.Row
        try:
            con.execute("PRAGMA busy_timeout=5000")
            # Never switch a live database while an older client might change it
            # back to WAL. The explicit offline migration requires stopped clients.
            mode = con.execute("PRAGMA journal_mode").fetchone()[0]
            if mode.lower() != "delete":
                raise sqlite3.OperationalError(
                    f"unsafe journal mode {mode}; stop all clients and run "
                    "python -m agent_lease_mcp.sqlite_migrate --all-clients-stopped DATABASE"
                )
            yield con
            con.commit()
        finally:
            con.close()

    # ── nájmy ────────────────────────────────────────────────────────────────











    # ── přítomnost ───────────────────────────────────────────────────────────



    # ── vzkazy ───────────────────────────────────────────────────────────────



    # ── probuzení a potvrzení příjmu ─────────────────────────────────────────






    # ── limity a failover ────────────────────────────────────────────────────











    def mark_notified(self, key: str) -> bool:
        """True, pokud je to poprvé (a tedy se má poslat)."""
        with self._connect() as con:
            return bool(con.execute("INSERT OR IGNORE INTO notified(key, at) VALUES(?,?)",
                                    (key, time.time())).rowcount)

    def was_notified(self, key: str) -> bool:
        with self._connect() as con:
            return con.execute("SELECT 1 FROM notified WHERE key=?", (key,)).fetchone() is not None


    def recent_audit(self, actions: tuple[str, ...], since_id: int = 0, limit: int = 50) -> list[dict]:
        marks = ",".join("?" * len(actions))
        with self._connect() as con:
            rows = con.execute(
                f"SELECT id, at, agent, action, path, detail FROM audit WHERE id>? "
                f"AND action IN ({marks}) ORDER BY id LIMIT ?", (since_id, *actions, limit),
            ).fetchall()
        return [dict(r) for r in rows]










    # ── audit ────────────────────────────────────────────────────────────────

    def record(self, agent: str, action: str, path: str = "", detail: str = "") -> None:
        with self._connect() as con:
            self._record(con, agent, action, path, detail)


    @staticmethod
    def _record(
        con: sqlite3.Connection, agent: str, action: str, path: str = "", detail: str = ""
    ) -> None:
        con.execute(
            "INSERT INTO audit(at, agent, action, path, detail) VALUES(?,?,?,?,?)",
            (time.time(), agent, action, path, detail),
        )

















    def prune(self, older_than_days: int | None = None) -> dict[str, int]:
        """
        Retence (APP-012): smaže zprávy a audit starší než N dní.

        Chráněný je jen *úkol* (`task`) s nedokončeným doručením
        (pending/leased/started/needs_review). Chat/control/result s doručením
        `pending` se nikdy „nedokončí" (nejde je převzít ani potvrdit), takže by
        jinak zůstaly navždy (Nox, review 16. 10.). Odpověď na smazanou zprávu
        zůstává, jen ztratí odkaz — foreign_keys v SQLite nejsou zapnuté, takže by
        visící reply_to nikdo nechytil.
        """
        days = self.settings.retention_days if older_than_days is None else older_than_days
        if days < 0:
            raise ValueError("days must not be negative")
        cutoff = time.time() - days * 86400
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            # shortcut: retain workflow-linked messages; add explicit archival before pruning workflow evidence.
            doomed = [
                r["id"] for r in con.execute(
                    "SELECT id FROM messages m WHERE sent_at < ? AND NOT (m.kind = 'task' "
                    "AND EXISTS (SELECT 1 FROM deliveries d WHERE d.message_id = m.id AND "
                    f"d.state IN {sql_in(UNFINISHED_TASK)})) "
                    "AND NOT EXISTS (SELECT 1 FROM coord_steps c WHERE c.task_id=m.id) "
                    "AND NOT EXISTS (SELECT 1 FROM coord_dispatch c WHERE c.task_id=m.id "
                    "OR (m.agent='coordinator' AND c.dedupe_key=m.dedupe_key)) "
                    "AND NOT EXISTS (SELECT 1 FROM fix_tasks f WHERE f.message_id=m.id) "
                    "AND NOT EXISTS (SELECT 1 FROM fix_loops f WHERE f.message_id=m.id) "
                    "AND NOT EXISTS (SELECT 1 FROM research_msgs r WHERE r.message_id=m.id) "
                    "AND NOT EXISTS (SELECT 1 FROM research_attempts r WHERE r.message_id=m.id)",
                    (cutoff,),
                )
            ]
            for i in range(0, len(doomed), 500):
                chunk = doomed[i:i + 500]
                marks = ",".join("?" * len(chunk))
                # foreign_keys v SQLite nejsou zapnuté — závislé řádky mazat ručně,
                # jinak by potvrzení a screening zůstaly navždy (Nox, review 17. 10.).
                for table in ("deliveries", "receipts", "screens", "task_metadata", "task_paths"):
                    con.execute(f"DELETE FROM {table} WHERE message_id IN ({marks})", chunk)
                con.execute(f"DELETE FROM messages WHERE id IN ({marks})", chunk)
            if doomed:
                con.execute(
                    "UPDATE messages SET reply_to = NULL WHERE reply_to IS NOT NULL "
                    "AND reply_to NOT IN (SELECT id FROM messages)"
                )
            audit = con.execute("DELETE FROM audit WHERE at < ?", (cutoff,)).rowcount
        return {"messages": len(doomed), "audit": audit}

    def audit_log(self, *, limit: int = 200, before_id: int = 0, action: str = "", agent: str = "",
                  q: str = "", exclude: tuple[str, ...] = ()) -> list[dict]:
        """Historie akcí pro web: filtr podle akce, aktéra a textu, stránkování od nejnovějších."""
        where, args = ["1=1"], []
        if before_id > 0:
            where.append("id < ?")
            args.append(int(before_id))
        if action:
            where.append("action = ?")
            args.append(action)
        if agent:
            where.append("agent = ?")
            args.append(agent)
        if q:
            where.append("(path LIKE ? ESCAPE '!' OR detail LIKE ? ESCAPE '!')")
            like = "%" + q.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
            args += [like, like]
        if exclude:
            where.append(f"action NOT IN ({','.join('?' * len(exclude))})")
            args += list(exclude)
        with self._connect() as con:
            rows = con.execute(f"SELECT id, at, agent, action, path, detail FROM audit WHERE {' AND '.join(where)} "
                               "ORDER BY id DESC LIMIT ?", (*args, max(1, min(int(limit), 500)))).fetchall()
        return [dict(r) for r in rows]

    def history(self, limit: int = 50, path: str | None = None) -> list[dict]:
        """Kdo na co sáhl a jak to dopadlo — odpověď na 'proč mě to zablokovalo'."""
        now = time.time()
        sql = "SELECT * FROM audit"
        args: tuple = ()
        if path:
            sql += " WHERE path = ?"
            args = (normalize_path(path),)
        sql += " ORDER BY id DESC LIMIT ?"
        args += (_limit(limit),)
        with self._connect() as con:
            rows = con.execute(sql, args).fetchall()
        return [
            {
                "agent": r["agent"],
                "action": r["action"],
                "path": r["path"],
                "detail": r["detail"],
                "seconds_ago": int(now - r["at"]),
            }
            for r in rows
        ]
