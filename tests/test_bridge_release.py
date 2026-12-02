"""Nájmy headless běhu patří jeho úkolu a most je po běhu vrátí (2. 12.: blokovaly 30 min)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from agent_lease_mcp import bridge as br
from agent_lease_mcp.bridge import Bridge, RunResult
from agent_lease_mcp.store import Store


def _guard(payload: dict, db: Path, extra: dict) -> int:
    env = {"PATH": "/usr/bin:/bin", "AGENT_NAME": "codex", "AGENT_LEASE_DB": str(db),
           "PYTHONPATH": str(Path(__file__).resolve().parent.parent / "src"), **extra}
    return subprocess.run([sys.executable, "-m", "agent_lease_mcp.guard"], input=json.dumps(payload),
                          capture_output=True, text=True, check=False, env=env).returncode


def test_guard_in_a_bridge_run_tags_leases_with_the_task(tmp_path):
    db = tmp_path / "room.db"
    script = tmp_path / "run.sh"
    script.write_text("echo TEST ONLY")
    run = {"tool_name": "Bash", "cwd": str(tmp_path), "tool_input": {"command": "./run.sh"}, "session_id": "s-headless"}
    assert _guard(run, db, {"AGENT_LEASE_BRIDGE_TASK": "42"}) == 0
    assert Store(db).holder_of(str(script)).purpose == "auto (running script)"
    interactive = tmp_path / "mine.sh"
    interactive.write_text("echo TEST ONLY")
    assert _guard(run | {"tool_input": {"command": "./mine.sh"}, "session_id": "s-human"}, db, {}) == 0
    assert Store(db).release_bridge_run("codex", 42) == [str(script.resolve())]
    assert Store(db).holder_of(str(interactive)) is not None   # interaktivní relace beze změny
    assert Store(db).release_bridge_run("codex", 42) == []


def test_bridge_releases_run_leases_after_a_confirmed_end(tmp_path, monkeypatch):
    store = Store(tmp_path / "room.db")
    mid = store.send("michal", "codex", "TEST ONLY", kind="task")
    target = str(tmp_path / "x.sh")

    def fake_run(template, prompt, **kw):
        store.edit_gate(target, "codex", purpose="auto (running script)", session=f"bridge-run-{mid}")
        return RunResult(True, "ok")

    monkeypatch.setattr(br, "run_command", fake_run)
    Bridge(store, "codex", "echo {prompt}", interactive_grace=0, after_message_id=0).step()
    assert store.holder_of(target) is None

    mid2 = store.send("michal", "codex", "TEST ONLY 2", kind="task")

    def leaky_run(template, prompt, **kw):   # úklid nepotvrzen: proces může žít, nájem zůstává
        store.edit_gate(target, "codex", purpose="auto (running script)", session=f"bridge-run-{mid2}")
        return RunResult(False, "could not verify", cleanup_failed=True)

    monkeypatch.setattr(br, "run_command", leaky_run)
    Bridge(store, "codex", "echo {prompt}", interactive_grace=0, after_message_id=0).step()
    assert store.holder_of(target) is not None


def test_lease_shared_with_another_session_is_not_released_by_the_bridge(tmp_path):
    """Review #83 P1: interaktivní relace téhož agenta sáhne na nájem běhu → most ho nevrátí."""
    store = Store(tmp_path / "room.db")
    target = str(tmp_path / "run.sh")
    store.edit_gate(target, "codex", purpose="auto (running script)", session="bridge-run-42")
    store.edit_gate(target, "codex", purpose="auto (running script)", session="s-human")
    assert store.release_bridge_run("codex", 42) == []
    assert store.holder_of(target) is not None
    other = str(tmp_path / "edit.py")   # i u editačního nájmu
    store.edit_gate(other, "codex", session="bridge-run-43")
    store.edit_gate(other, "codex", session="s-human")
    assert store.release_bridge_run("codex", 43) == [] and store.holder_of(other) is not None
    own = str(tmp_path / "own.sh")   # tentýž běh znovu: nájem dál patří jemu
    store.edit_gate(own, "codex", purpose="auto (running script)", session="bridge-run-44")
    store.edit_gate(own, "codex", purpose="auto (running script)", session="bridge-run-44")
    assert store.release_bridge_run("codex", 44) == [str((tmp_path / "own.sh").resolve())]


def test_second_bridge_run_on_the_same_path_shares_the_lease(tmp_path):
    store = Store(tmp_path / "room.db")
    target = str(tmp_path / "run.sh")
    store.edit_gate(target, "codex", purpose="auto (running script)", session="bridge-run-42")
    store.edit_gate(target, "codex", purpose="auto (running script)", session="bridge-run-43")
    assert store.release_bridge_run("codex", 42) == [] and store.release_bridge_run("codex", 43) == []
    assert store.holder_of(target) is not None   # sdílený nájem vyprší sám (TTL)
