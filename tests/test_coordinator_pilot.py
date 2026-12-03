"""Disposable broker pilot; agent/human roles are synthetic, B7 results are never imported."""

import os
import threading
import time

import pytest
from test_fix_tasks import policy as fix_policy
from test_quality import commit, git
from test_quality_runner import make_repo, write_policy

from agent_lease_mcp.broker import RemoteStore, serve
from agent_lease_mcp.config import Settings
from agent_lease_mcp.quality_runner import verify_limits
from agent_lease_mcp.store import Store


@pytest.mark.parametrize("with_runner", [False, pytest.param(True, marks=pytest.mark.skipif(
    os.environ.get("AGENT_LEASE_QUALITY_E2E") != "1", reason="requires bounded delegated E2E scope"))])
def test_coordinator_broker_pilot(tmp_path, monkeypatch, with_runner):
    monkeypatch.delenv("AGENT_LEASE_QUALITY_AUTORUN", raising=False)
    if with_runner:
        verify_limits()
    repo = make_repo(tmp_path)
    base = commit(repo, {
        ".agent-lease/quality.toml": '''version=1
language="python"
[checks.tests]
command=["python","-m","unittest","discover","-s","tests"]
[checks.lint]
command=["python","-m","compileall","-q","src"]
[checks.build]
command=["python","-m","compileall","-q","src"]
''',
        "src/app.py": "answer = 41\n",
        "tests/test_app.py": "import unittest,sys,pathlib\n"
                             "sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))\n"
                             "from src.app import answer\n"
                             "class App(unittest.TestCase):\n def test_answer(self): self.assertEqual(answer,42)\n"})
    commit(repo, {"README.md": "TEST ONLY disposable coordinator pilot\n"})
    settings = Settings(tmp_path / "room" / "room.db", "codex", 1800,
                        task_senders=frozenset({"coordinator", "codex", "claude-code"}))
    store = Store(settings=settings)
    (store.db_path.parent / "human-name").write_text("michal")
    fix_policy(store, repo, agents=("claude-code",))
    if with_runner:
        write_policy(store, repo)
    sock = tmp_path / "pilot.sock"
    plan_id, previous = None, base
    for ordinal in range(2):
        server = serve(settings, sock)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            remote = RemoteStore(settings, sock)
            if plan_id is None:
                draft = remote.coordinator_create("codex", {"repo": str(repo), "base": base, "steps": [
                    {"agent": "claude-code", "reviewer": "codex", "text": f"TEST ONLY pilot {n}",
                     "allowed": ["src"]} for n in range(2)]})
                plan_id = draft["id"]
                policy = store.db_path.parent / "coordinator.toml"
                policy.write_text(f'version=1\nenabled=true\nplans=["{draft["hash"]}"]\n')
                policy.chmod(0o600)
            for agent in ("codex", "claude-code"):
                remote.heartbeat(agent, status="TEST ONLY pilot ready")
            store = Store(settings=settings)  # reconnect to retained evidence after broker restart
            store._coordinator_sweep()
            inspect = remote.coordinator_inspect(plan_id, viewer="codex")
            task = inspect["bindings"][ordinal]["task_id"]
            assert remote.fix_task(task)["base_commit"] == previous
            assert remote.lease_next("claude-code") is None
            assert store.approve_fix(task, "claude-code", "michal", "TEST ONLY simulated approval")
            delivery = remote.lease_next("claude-code", start=True)
            assert delivery.message_id == task
            # A deterministic fixture stands in for the model/fix runner; this is not a live write approval.
            head = commit(repo, {"src/app.py": f"answer = 42\n# TEST ONLY step {ordinal}\n"})
            assert remote.complete(task, "claude-code", delivery.lease_token, "succeeded", "TEST ONLY Done")
            rid = remote.fix_record_result("claude-code", task, head)
            assert remote.review_get(rid)["base_commit"] == base  # deliberately cumulative
            store._coordinator_sweep()
            review_task = remote.lease_next("codex", start=True)
            assert f"Review #{rid}" in review_task.text
            assert not [c for c in remote.claims() if c.agent == "codex"]
            assert remote.complete(review_task.message_id, "codex", review_task.lease_token,
                                   "succeeded", "TEST ONLY synthetic reviewer")
            remote.review_verdict("codex", rid, "approved", head, security="pass", reviewer_findings=[])
            store._coordinator_sweep()
            if not with_runner:
                assert not remote.quality_requests()  # absent operator policy cannot become PASS
                assert remote.coordinator_inspect(plan_id, viewer="codex")["bindings"][1]["task_id"] is None
                assert remote.coordinator_inspect(plan_id, viewer="codex")["state"] != "done"
                return
            deadline = time.monotonic() + 40
            while time.monotonic() < deadline:
                requests = remote.quality_requests()
                if requests[0]["state"] not in {"queued", "running"}:
                    break
                time.sleep(.05)
            assert requests[0]["state"] == "completed", requests
            run = remote.quality_get(requests[0]["run_id"])
            assert run["executed"] and run["overall_status"] == "PASS", run
            assert run["commit_sha"] == head and run["review_id"] == rid
            store._coordinator_sweep()
            previous = head
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=10)
        assert not thread.is_alive()
    store = Store(settings=settings)
    store._coordinator_sweep()
    assert store.coordinator_inspect(plan_id, viewer="codex")["state"] == "done"
    assert len(store.quality_requests()) == 2
    assert git(repo, "rev-parse", "HEAD") == previous
