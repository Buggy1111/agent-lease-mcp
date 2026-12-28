from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

import pytest

from agent_lease_mcp.broker import DatabaseBusyError, RemoteStore, open_store, ping, serve
from agent_lease_mcp.config import Settings


@pytest.fixture
def broker(tmp_path: Path):
    settings = Settings(tmp_path / "room.db", "codex", 1800)
    sock = tmp_path / "b.sock"
    server = serve(settings, sock)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield settings, sock
    server.shutdown()
    server.server_close()


def test_socket_is_private_and_alive(broker):
    _, sock = broker
    assert oct(sock.stat().st_mode & 0o777) == "0o600"
    assert ping(sock)


def test_bridge_metering_authority_roundtrips_without_lease_only_writes(broker):
    settings, sock = broker
    remote = RemoteStore(settings, sock)
    mid = remote.send("michal", "codex", "task", kind="task")
    d = remote.lease_next("codex")
    assert remote.ack(mid, "codex", "started", lease_token=d.lease_token)
    key = remote.begin_usage(mid, "codex", d.lease_token)
    assert key and remote.begin_usage(mid, "codex", d.lease_token) is None
    usage = {"source": "codex-jsonl", "input_tokens": 10, "output_tokens": 2,
             "cache_read_tokens": 0}
    assert not remote.record_usage(mid, "codex", d.lease_token, usage)
    assert remote.record_usage(mid, "codex", d.lease_token, usage, report_key=key)
    assert remote.usage_summary()["input_tokens"] == 10
    assert remote.complete(mid, "codex", d.lease_token, "succeeded", "done")


def test_quality_recovery_does_not_block_broker_start_when_database_is_locked(tmp_path):
    settings = Settings(tmp_path / "room.db", "codex", 1800)
    sock = tmp_path / "startup.sock"
    server = serve(settings, sock)
    lock = sqlite3.connect(settings.db_path)
    lock.execute("BEGIN EXCLUSIVE")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        # Ping does not need the database. A busy quality recovery must leave
        # the existing broker available instead of killing its serving thread.
        assert ping(sock, timeout=1)
    finally:
        lock.rollback()
        lock.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    assert not thread.is_alive()


def test_remote_store_mirrors_store_including_dataclasses(broker):
    settings, sock = broker
    remote = RemoteStore(settings, sock)
    res = remote.claim(["/tmp/x.txt"], agent="codex")
    assert res.ok and res.granted
    other = remote.claim(["/tmp/x.txt"], agent="claude-code")
    assert not other.ok and other.conflicts[0].agent == "codex"
    mid = remote.send("michal", "codex", "task", kind="task")
    d = remote.lease_next("codex")
    assert d.message_id == mid and d.kind.value == "task" and d.lease_token
    assert remote.ack(mid, "codex", "succeeded", lease_token=d.lease_token)


def test_remote_store_resolves_relative_paths_in_client_cwd(broker, tmp_path, monkeypatch):
    settings, sock = broker
    client_cwd = tmp_path / "client"
    client_cwd.mkdir()
    monkeypatch.chdir(client_cwd)
    remote = RemoteStore(settings, sock)

    assert remote.claim(["src/a.py"], agent="codex").granted == [
        str(client_cwd / "src/a.py")
    ]
    mid = remote.send("michal", "codex", "task", kind="task", paths=["src/b.py"])

    from agent_lease_mcp.store import Store
    with Store(settings=settings)._connect() as con:
        assert con.execute(
            "SELECT path FROM task_paths WHERE message_id=?", (mid,)
        ).fetchone()[0] == str(client_cwd / "src/b.py")


def test_worker_activation_roundtrips_over_broker(broker):
    settings, sock = broker
    remote = RemoteStore(settings, sock)
    from agent_lease_mcp.store import Store

    direct = Store(settings=settings)
    old = direct.send("michal", "codex", "old", kind="task")

    assert remote.worker_activation("codex") == old
    assert remote.worker_activation("codex", include_existing=True) == old


def test_provider_state_roundtrips_over_broker(broker):
    settings, sock = broker
    remote = RemoteStore(settings, sock)
    remote.report_provider_state("codex", "available", "codex_app_server", observed_at=123)

    assert remote.provider_state("codex") == {
        "agent": "codex", "state": "available", "source": "codex_app_server",
        "observed_at": 123.0, "resets_at": None, "reason": "",
    }
    assert remote.clear_provider_state("codex")
    assert remote.provider_state("codex") is None


def test_errors_cross_the_socket(broker):
    settings, sock = broker
    remote = RemoteStore(settings, sock)
    with pytest.raises(PermissionError):
        remote.send("unconfigured-x-1", "codex", "rm", kind="task")
    with pytest.raises(AttributeError):
        remote.__getattr__("_connect")  # jen povolené metody


def test_locked_database_is_distinguished_and_recovers(broker):
    settings, sock = broker
    remote = RemoteStore(settings, sock)
    lock = sqlite3.connect(settings.db_path, check_same_thread=False)
    lock.execute("BEGIN EXCLUSIVE")

    def release():
        time.sleep(6)
        lock.rollback()
        lock.close()

    thread = threading.Thread(target=release)
    thread.start()
    try:
        with pytest.raises(DatabaseBusyError):
            remote.provider_state("synthetic")
    finally:
        thread.join()
    assert remote.provider_state("synthetic") is None


def test_broker_busy_error_does_not_replay_a_write(tmp_path, monkeypatch):
    from agent_lease_mcp.store import Store

    calls = []

    def busy(*args, **kwargs):
        calls.append(1)
        error = sqlite3.OperationalError("database is locked")
        error.sqlite_errorcode = sqlite3.SQLITE_BUSY
        raise error

    monkeypatch.setattr(Store, "send", busy)
    settings = Settings(tmp_path / "room.db", "codex", 1800)
    sock = tmp_path / "busy.sock"
    server = serve(settings, sock)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with pytest.raises(DatabaseBusyError):
            RemoteStore(settings, sock).send("michal", "codex", "synthetic", kind="task")
        assert calls == [1]
    finally:
        server.shutdown()
        server.server_close()


def test_only_sqlite_lock_codes_are_treated_as_transient():
    from agent_lease_mcp.broker import database_busy

    error = sqlite3.OperationalError("synthetic error")
    error.sqlite_errorcode = sqlite3.SQLITE_BUSY | (2 << 8)
    assert database_busy(error)
    error.sqlite_errorcode = sqlite3.SQLITE_IOERR
    assert not database_busy(error)
    assert not database_busy(sqlite3.OperationalError("unsafe journal mode"))


def test_unknown_method_is_refused(broker):
    import json
    import socket
    _, sock = broker
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(str(sock))
        s.sendall(b'{"method":"_connect","args":[]}\n')
        reply = json.loads(s.makefile().readline())
    assert reply["ok"] is False and reply["error"] == "PermissionError"


def test_open_store_falls_back_to_sqlite_without_broker(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("AGENT_LEASE_DB", str(tmp_path / "x.db"))
    monkeypatch.delenv("AGENT_LEASE_SOCKET", raising=False)
    from agent_lease_mcp.store import Store
    assert isinstance(open_store(), Store)


def test_second_broker_refuses_and_stale_socket_is_cleaned(tmp_path: Path):
    settings = Settings(tmp_path / "room.db", "codex", 1800)
    sock = tmp_path / "b.sock"
    first = serve(settings, sock)
    threading.Thread(target=first.serve_forever, daemon=True).start()
    with pytest.raises(RuntimeError):
        serve(settings, sock)
    first.shutdown()
    first.server_close()
    again = serve(settings, sock)  # soubor zůstal, nikdo neposlouchá → uklidit
    again.server_close()


def test_broker_refuses_human_privileges_from_socket_clients(tmp_path):
    """Security review: přes broker chodí jen agenti — actor/viewer=None (práva
    člověka) se odmítne."""
    from agent_lease_mcp.broker import _NEEDS_ACTOR, _NEEDS_VIEWER

    assert {"retry", "cancel"} <= _NEEDS_ACTOR and "jobs" in _NEEDS_VIEWER


def test_remote_store_waits_for_a_restarting_broker(tmp_path: Path):
    """Restart brokeru nesmí shodit bridge ani budík (ConnectionRefusedError)."""
    import time

    settings = Settings(tmp_path / "room.db", "codex", 1800)
    sock = tmp_path / "b.sock"
    first = serve(settings, sock)
    threading.Thread(target=first.serve_forever, daemon=True).start()
    remote = RemoteStore(settings, sock, connect_retry=5)
    assert remote.peers() == []
    first.shutdown()
    first.server_close()
    servers = []

    def restart():
        time.sleep(0.5)
        servers.append(serve(settings, sock))
        servers[0].serve_forever()

    threading.Thread(target=restart, daemon=True).start()
    try:
        assert remote.peers() == []  # počká na nový broker místo pádu
    finally:
        if servers:
            servers[0].shutdown()
            servers[0].server_close()


def test_remote_store_gives_up_when_broker_stays_down(tmp_path: Path):
    import time

    settings = Settings(tmp_path / "room.db", "codex", 1800)
    remote = RemoteStore(settings, tmp_path / "missing.sock", connect_retry=0.3)
    started = time.monotonic()
    with pytest.raises(FileNotFoundError):
        remote.peers()
    assert time.monotonic() - started < 2


def test_dropped_reply_is_a_connection_error_not_a_json_error(tmp_path: Path):
    import socket as socketlib

    sock = tmp_path / "drop.sock"
    server = socketlib.socket(socketlib.AF_UNIX)
    server.bind(str(sock))
    server.listen(1)

    def drop():
        conn, _ = server.accept()
        conn.recv(65536)
        conn.close()  # broker spadl po přijetí požadavku

    threading.Thread(target=drop, daemon=True).start()
    remote = RemoteStore(Settings(tmp_path / "room.db", "codex", 1800), sock)
    with pytest.raises(ConnectionResetError):
        remote.peers()
    server.close()


def test_every_store_method_used_through_the_broker_is_proxied():
    """Regrese 21. 10.: codex-wake volal task_summary, broker ho neznal → pád ve smyčce."""
    import re

    import agent_lease_mcp
    from agent_lease_mcp.broker import METHODS
    from agent_lease_mcp.store import Store

    store_methods = {m for m in dir(Store) if not m.startswith("_")}
    package = Path(agent_lease_mcp.__file__).parent
    missing = {}
    for module in package.glob("*.py"):
        source = module.read_text(encoding="utf-8")
        if "open_store" not in source or module.name == "broker.py":
            continue
        used = set(re.findall(r"\b_?store\.(\w+)\(", source))
        # Záměrně jen pro důvěryhodný přímý přístup k DB (agent je přes broker nesmí):
        # volající je na jejich nedostupnost připravený (try/except).
        local_only = {"set_screen"}
        gaps = sorted(m for m in used if m in store_methods and m not in METHODS
                      and m not in local_only)
        if gaps:
            missing[module.name] = gaps
    assert missing == {}


def test_codex_wake_recovery_path_works_over_the_broker(broker, tmp_path, monkeypatch):
    import os
    import stat

    from agent_lease_mcp.codex_wake import CodexWake

    settings, sock = broker
    bindir = tmp_path / "bin"
    bindir.mkdir()
    fake = bindir / "codex"
    fake.write_text("#!/bin/sh\nexit 0\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bindir}:{os.environ['PATH']}")
    remote = RemoteStore(settings, sock)
    wake = CodexWake(remote, "nox", tmp_path / "cursor")
    wake.step()  # baseline
    remote.report_provider_state("codex-bridge", "limited", "test")
    remote.report_provider_state("codex-bridge", "available", "test")
    wake.step()  # dřív AttributeError: task_summary


def test_open_store_with_explicit_socket_never_falls_back(tmp_path: Path, monkeypatch):
    """Review Nox #438: vyžádaný broker (sandbox) nesmí potichu přejít na přímé SQLite."""
    monkeypatch.setenv("AGENT_LEASE_DB", str(tmp_path / "x.db"))
    monkeypatch.setenv("AGENT_LEASE_SOCKET", str(tmp_path / "missing.sock"))
    assert isinstance(open_store(), RemoteStore)


def test_open_store_waits_for_a_restarting_broker(tmp_path: Path, monkeypatch):
    """Socket existuje, broker zrovna neodpovídá (restart) → počkat, ne přejít na SQLite."""
    import time

    monkeypatch.setenv("AGENT_LEASE_DB", str(tmp_path / "room.db"))
    monkeypatch.delenv("AGENT_LEASE_SOCKET", raising=False)
    settings = Settings.from_env()
    from agent_lease_mcp.broker import default_socket_path
    sock = default_socket_path(settings)
    first = serve(settings, sock)
    first.server_close()  # zastaralý socket: soubor je, nikdo neposlouchá
    servers = []

    def restart():
        time.sleep(0.5)
        servers.append(serve(settings, sock))
        servers[0].serve_forever()

    threading.Thread(target=restart, daemon=True).start()
    try:
        assert isinstance(open_store(settings), RemoteStore)
    finally:
        if servers:
            servers[0].shutdown()
            servers[0].server_close()


def test_open_store_waits_through_socket_replacement(tmp_path: Path, monkeypatch):
    from agent_lease_mcp import broker as broker_mod

    settings = Settings(tmp_path / "room.db", "codex", 1800)
    monkeypatch.delenv("AGENT_LEASE_SOCKET", raising=False)
    monkeypatch.delenv("AGENT_LEASE_REQUIRE_BROKER", raising=False)
    sock = broker_mod.default_socket_path(settings)
    sock.touch()
    probes = []

    def restarting(path):
        probes.append(path)
        if len(probes) == 1:
            path.unlink()
            return False
        path.touch()
        return True

    monkeypatch.setattr(broker_mod, "ping", restarting)
    monkeypatch.setattr(broker_mod.time, "sleep", lambda _: None)
    assert isinstance(broker_mod.open_store(settings), RemoteStore)
    assert len(probes) == 2


def test_open_store_falls_back_when_a_stale_socket_never_answers(tmp_path: Path, monkeypatch):
    from agent_lease_mcp.broker import default_socket_path
    from agent_lease_mcp.store import Store

    monkeypatch.setenv("AGENT_LEASE_DB", str(tmp_path / "room.db"))
    monkeypatch.delenv("AGENT_LEASE_SOCKET", raising=False)
    settings = Settings.from_env()
    server = serve(settings, default_socket_path(settings))
    server.server_close()
    assert default_socket_path(settings).exists()
    assert isinstance(open_store(settings, restart_wait=0.3), Store)


def test_doctor_reads_the_room_through_the_broker(broker, monkeypatch, capsys):
    """Review Nox #448: doctor šel přímým Store() (migrace + retence = zápis) mimo broker."""
    import json

    from agent_lease_mcp import doctor

    settings, sock = broker
    monkeypatch.setenv("AGENT_LEASE_DB", str(settings.db_path))
    monkeypatch.setenv("AGENT_LEASE_SOCKET", str(sock))
    monkeypatch.setenv("AGENT_NAME", "codex")
    import agent_lease_mcp.broker as broker_mod

    real_open = broker_mod.open_store
    opened = []

    def spy(s=None, **kw):
        store = real_open(s, **kw)
        opened.append(type(store).__name__)
        return store

    monkeypatch.setattr(broker_mod, "open_store", spy)
    doctor.run_doctor(json_output=True)
    checks = json.loads(capsys.readouterr().out)["checks"]
    assert opened == ["RemoteStore"]
    assert not [c for c in checks if "could not be inspected" in c["message"]]
    assert any(c["id"] == "activation_baselines" for c in checks)


def test_services_requiring_the_broker_never_fall_back(tmp_path: Path, monkeypatch):
    """Review Nox #454: bridge/wake startují dřív, než broker (Type=simple) naváže socket."""
    monkeypatch.setenv("AGENT_LEASE_DB", str(tmp_path / "room.db"))
    monkeypatch.delenv("AGENT_LEASE_SOCKET", raising=False)
    monkeypatch.setenv("AGENT_LEASE_REQUIRE_BROKER", "1")
    assert isinstance(open_store(), RemoteStore)  # socket ještě neexistuje


def test_bridge_unit_requires_the_broker():
    unit = Path(__file__).parents[1] / "deploy" / "systemd" / "agent-lease-bridge@.service"
    assert "Environment=AGENT_LEASE_REQUIRE_BROKER=1" in unit.read_text()


def test_outcome_over_the_broker_needs_a_viewer_and_respects_it(broker):
    """wait() čte přes broker: bez viewera nic, cizí viewer nic, účastník ano."""
    from agent_lease_mcp.broker import RemoteStore

    settings, sock = broker
    remote = RemoteStore(settings, sock)
    mid = remote.send("claude-code", "codex", "zrevidni", kind="task")
    with pytest.raises(PermissionError):
        remote.outcome(mid)
    with pytest.raises(PermissionError):
        remote.outcome(mid, viewer=None)
    with pytest.raises(PermissionError):
        remote.outcome(mid, viewer="cizinec")
    assert remote.outcome(mid, viewer="claude-code")["state"] == "pending"


def test_agents_cannot_write_screening_results_through_the_broker():
    from agent_lease_mcp.broker import METHODS
    assert "set_screen" not in METHODS and "approve_quarantine" not in METHODS
    assert "resume" not in METHODS


def test_session_scoped_release_works_over_the_broker(broker, tmp_path):
    """Audit 11.11. #2: Stop hook jde přes broker; session se musí přenést."""
    from agent_lease_mcp.broker import RemoteStore

    settings, sock = broker
    remote = RemoteStore(settings, sock)
    assert remote.edit_gate(str(tmp_path / "a"), "claude-code", session="s1") is None
    assert remote.edit_gate(str(tmp_path / "b"), "claude-code", session="s2") is None
    assert remote.release_session("claude-code", "s1") == [str(tmp_path / "a")]
    assert [c.path for c in remote.claims()] == [str(tmp_path / "b")]


def test_agents_cannot_prune_history_through_the_broker(broker):
    """Audit 11.11. #7a: `prune(0)` přes socket by smazal celý audit."""
    from agent_lease_mcp.broker import METHODS, RemoteStore

    settings, sock = broker
    assert "prune" not in METHODS
    with pytest.raises(AttributeError):
        RemoteStore(settings, sock).prune(0)


def test_rpc_start_cannot_skip_the_checkpoint_hold(broker):
    """A6 přes skutečné RPC brokeru, ne jen přes Bridge/server wrapper (Nox #566/P1)."""
    settings, sock = broker
    remote = RemoteStore(settings, sock)
    mid = remote.send("michal", "codex", "úkol", kind="task")
    d = remote.lease_next("codex", lease_seconds=60, start=True)
    assert remote.checkpoint(mid, "codex", d.lease_token, "krok 1", "krok 2", "h", "f")
    assert remote.complete(mid, "codex", d.lease_token, "needs_review", "přerušeno")
    from agent_lease_mcp.store import Store
    assert Store(settings=settings).retry(mid, "codex")   # člověk (web), ne agent přes RPC
    assert remote.lease_next("codex", start=True) is None
    job = next(j for j in remote.jobs("codex", viewer="codex") if j["id"] == mid)
    assert job["state"] == "needs_review" and job["last_error"].startswith("checkpoint:")


def test_review_state_machine_over_broker_and_human_methods_refused(broker, tmp_path):
    import json
    import socket
    settings, sock = broker
    remote = RemoteStore(settings, sock)
    head = "a" * 40
    review = remote.review_open("claude-code", str(tmp_path), "B3", "codex", "", head, [])
    assert review["state"] == "awaiting_review"
    with pytest.raises(PermissionError):
        remote.review_verdict("claude-code", review["id"], "approved", head, security="pass", reviewer_findings=[])
    assert remote.review_verdict("codex", review["id"], "approved", head, security="pass", reviewer_findings=[])["state"] == "approved"
    assert remote.review_approved(str(tmp_path), head)["id"] == review["id"]
    for method in ("review_grant_cycle", "review_human_close"):
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(str(sock))
            s.sendall(json.dumps({"method": method, "args": ["michal", review["id"], "x"]}).encode() + b"\n")
            reply = json.loads(s.makefile().readline())
        assert reply["ok"] is False and reply["error"] == "PermissionError"


def _to_wal(db: Path) -> None:
    con = sqlite3.connect(db)
    assert con.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
    con.execute("CREATE TABLE IF NOT EXISTS old_client(id INTEGER)")
    con.execute("INSERT INTO old_client VALUES (42)")
    con.commit()
    con.close()


def test_broker_start_heals_database_left_in_wal(tmp_path):
    """14.–16. 12. 2026: starý klient přepnul DB do WAL a broker už nenaběhl."""
    settings = Settings(tmp_path / "room.db", "codex", 1800)
    server = serve(settings, tmp_path / "a.sock")
    server.RequestHandlerClass.store.send("michal", "codex", "zůstane", kind="task")
    server.server_close()
    _to_wal(settings.db_path)
    server = serve(settings, tmp_path / "b.sock")
    try:
        store = server.RequestHandlerClass.store
        assert store.inbox()[0]["text"] == "zůstane"
        assert store.recent_audit(("journal-heal",))
        with store._connect() as con:
            assert con.execute("SELECT id FROM old_client").fetchone()[0] == 42
    finally:
        server.server_close()


def test_heal_waits_while_the_old_client_is_connected(tmp_path):
    from agent_lease_mcp.sqlite_migrate import heal

    db = tmp_path / "room.db"
    assert heal(db) is False
    _to_wal(db)
    old = sqlite3.connect(db)
    old.execute("SELECT * FROM old_client").fetchall()
    with pytest.raises(sqlite3.OperationalError, match="locked"):
        heal(db)
    old.close()
    assert heal(db) is True
    assert heal(db) is False


def test_client_leaving_early_does_not_break_the_broker(broker, capfd):
    import socket
    _, sock = broker
    for _ in range(20):
        s = socket.socket(socket.AF_UNIX)
        s.connect(str(sock))
        s.sendall(b'{"method":"peers"}\n' * 3)
        s.close()
    time.sleep(0.5)
    assert ping(sock)
    assert "Traceback" not in capfd.readouterr().err


def test_heal_check_keeps_the_locks_of_this_process(tmp_path):
    """Zavření přímého deskriptoru by v procesu zrušilo POSIX zámky SQLite (security review)."""
    import subprocess
    import sys

    from agent_lease_mcp.sqlite_migrate import heal

    db = tmp_path / "room.db"
    writer = sqlite3.connect(db, isolation_level=None)
    writer.execute("CREATE TABLE t(id)")
    writer.execute("BEGIN IMMEDIATE")
    assert heal(db) is False
    other = subprocess.run([sys.executable, "-c", (
        "import sqlite3,sys; c=sqlite3.connect(sys.argv[1], timeout=0, isolation_level=None); "
        "c.execute('BEGIN IMMEDIATE')"), str(db)], capture_output=True, text=True, check=False)
    assert "locked" in other.stderr
    writer.close()
