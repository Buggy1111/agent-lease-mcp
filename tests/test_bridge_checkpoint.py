"""Průběžný checkpoint headless běhu: běh ho předá souborem, most uloží svým tokenem (TEST ONLY)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from agent_lease_mcp import bridge as br
from agent_lease_mcp import bridge_scope
from agent_lease_mcp.bridge import Bridge, RunResult
from agent_lease_mcp.store import Store


def _scoped(monkeypatch, mid: int, path) -> None:
    monkeypatch.setenv(bridge_scope.ENV, str(mid))
    monkeypatch.setenv(bridge_scope.CHECKPOINT_ENV, str(path))


def test_handoff_only_for_own_task_and_a_bridge_made_file(monkeypatch, tmp_path):
    handoff = br.CheckpointHandoff()
    _scoped(monkeypatch, 7, handoff.path)
    assert bridge_scope.handoff_checkpoint(7, "TEST ONLY krok 1", "krok 2")
    assert bridge_scope.read_handoff(handoff.path, [None])["step_done"] == "TEST ONLY krok 1"
    assert not bridge_scope.handoff_checkpoint(8, "TEST ONLY cizí úkol")
    assert not bridge_scope.handoff_checkpoint(7, "   ")
    assert not bridge_scope.handoff_checkpoint(7, "x" * 20_000)
    for bad in (tmp_path / "checkpoint.json",                                   # mimo dočasný adresář mostu
                Path(tempfile.gettempdir()) / "jiny-adresar" / "checkpoint.json",
                handoff.dir / "jiny.json"):
        _scoped(monkeypatch, 7, bad)
        assert bridge_scope.checkpoint_file() is None
        assert not bridge_scope.handoff_checkpoint(7, "TEST ONLY")
    link = Path(tempfile.mkdtemp(prefix="test-target-"))
    linked = Path(tempfile.gettempdir()) / f"{bridge_scope.CHECKPOINT_DIR_PREFIX}link{os.getpid()}"
    linked.symlink_to(link)
    try:
        _scoped(monkeypatch, 7, linked / "checkpoint.json")
        assert bridge_scope.checkpoint_file() is None   # symlinkovaný adresář se nepoužije
    finally:
        linked.unlink()
        link.rmdir()
    monkeypatch.delenv(bridge_scope.ENV)
    assert not bridge_scope.handoff_checkpoint(7, "TEST ONLY mimo běh mostu")


def test_read_handoff_ignores_bad_content(tmp_path):
    path = tmp_path / "checkpoint.json"
    path.write_text("{neplatný json")
    assert bridge_scope.read_handoff(path, [None]) is None
    path.write_text('{"step_done": 5}')
    assert bridge_scope.read_handoff(path, [None]) is None
    path.write_text('{"step_done": "ok"}')
    seen = [None]
    assert bridge_scope.read_handoff(path, seen)["step_done"] == "ok"
    assert bridge_scope.read_handoff(path, seen) is None   # stejný soubor podruhé nic nenese


def test_bridge_saves_the_run_checkpoint_with_its_own_lease(tmp_path, monkeypatch):
    store = Store(tmp_path / "room.db")
    mid = store.send("michal", "codex", "TEST ONLY dlouhý úkol", kind="task")

    def fake_run(template, prompt, **kw):
        env = kw["extra_env"]
        assert set(env) == {bridge_scope.ENV, bridge_scope.CHECKPOINT_ENV}   # token se běhu nepředává
        _scoped(monkeypatch, mid, env[bridge_scope.CHECKPOINT_ENV])
        assert bridge_scope.handoff_checkpoint(mid, "TEST ONLY hotový krok A", "krok B", "pytest 3 PASS")
        assert kw["on_tick"]() is True
        return RunResult(True, "ok")

    monkeypatch.setattr(br, "run_command", fake_run)
    Bridge(store, "codex", "echo {prompt}", interactive_grace=0, after_message_id=0).step()
    cp = store.get_checkpoint(mid, "codex")
    assert cp["step_done"] == "TEST ONLY hotový krok A" and cp["next_step"] == "krok B" and cp["attempt"] == 1
    assert (cp["git_head"], cp["dirty"]) == br.workspace.workspace_state(os.getcwd())   # otisk od mostu


def test_forged_fingerprint_in_the_file_is_ignored(tmp_path):
    """Security review #82: běh nesmí podvrhnout git_head/dirty a obejít bránu A6."""
    path = tmp_path / "checkpoint.json"
    path.write_text('{"step_done": "TEST ONLY", "git_head": "f" * 40, "dirty": "forged"}'.replace('"f" * 40', '"ffff"'))
    assert bridge_scope.read_handoff(path, [None]) == {"step_done": "TEST ONLY", "next_step": "", "evidence": ""}


def test_mcp_checkpoint_without_token_goes_through_the_bridge(tmp_path, monkeypatch):
    import importlib
    monkeypatch.setenv("AGENT_LEASE_DB", str(tmp_path / "room.db"))
    monkeypatch.setenv("AGENT_NAME", "codex")
    from agent_lease_mcp import server
    importlib.reload(server)
    handoff = br.CheckpointHandoff()
    _scoped(monkeypatch, 3, handoff.path)
    assert server.checkpoint(3, step_done="TEST ONLY krok") == {"ok": True, "id": 3, "via": "bridge"}
    assert server.checkpoint(4, step_done="TEST ONLY cizí")["ok"] is False


def test_reader_never_blocks_follows_or_overreads(tmp_path, monkeypatch):
    """Review #82 P1: FIFO, symlink a soubor větší, než hlásil stat, se odmítnou bez blokování."""
    import time
    fifo = tmp_path / "checkpoint.json"
    os.mkfifo(fifo)
    started = time.monotonic()
    assert bridge_scope.read_handoff(fifo, [None]) is None
    assert time.monotonic() - started < 3   # O_NONBLOCK: vrací hned; rezerva pro 0,75 CPU v B7, jinak by visel
    fifo.unlink()
    target = tmp_path / "real.json"
    target.write_text('{"step_done": "TEST ONLY"}')
    (tmp_path / "checkpoint.json").symlink_to(target)
    assert bridge_scope.read_handoff(tmp_path / "checkpoint.json", [None]) is None
    (tmp_path / "checkpoint.json").unlink()
    big = tmp_path / "checkpoint.json"
    big.write_text('{"step_done": "' + "x" * 20_000 + '"}')
    assert bridge_scope.read_handoff(big, [None]) is None
    real_fstat = os.fstat
    monkeypatch.setattr(bridge_scope.os, "fstat",   # soubor „narostl“ po fstat: čtení se zastaví na limitu
                        lambda fd: os.stat_result((*real_fstat(fd)[:6], 2, *real_fstat(fd)[7:])))
    assert bridge_scope.read_handoff(big, [None]) is None


def test_fifo_in_place_of_the_handoff_does_not_stall_supervision(tmp_path, monkeypatch):
    import time
    store = Store(tmp_path / "room.db")
    mid = store.send("michal", "codex", "TEST ONLY", kind="task")

    def fake_run(template, prompt, **kw):
        os.mkfifo(kw["extra_env"][bridge_scope.CHECKPOINT_ENV])
        started = time.monotonic()
        assert kw["on_tick"]() is True
        assert time.monotonic() - started < 3   # dohled (lease, pauza, timeout) běží dál; rezerva pro B7
        return RunResult(False, "timed out after 1 s")

    monkeypatch.setattr(br, "run_command", fake_run)
    Bridge(store, "codex", "echo {prompt}", interactive_grace=0, after_message_id=0).step()
    assert next(j for j in store.jobs("codex") if j["id"] == mid)["state"] == "needs_review"
