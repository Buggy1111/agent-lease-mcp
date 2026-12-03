"""Deterministic coordinator acceptance. Synthetic DB/repository; no model or live services."""

from __future__ import annotations

import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest
from test_fix_tasks import policy as fix_policy
from test_quality import commit, git
from test_quality_runner import make_repo, write_policy
from test_quality_runs import observation

from agent_lease_mcp._coordinator_dispatch import approved_plans
from agent_lease_mcp.config import Settings
from agent_lease_mcp.quality import inspect_repository
from agent_lease_mcp.quality_runner import load_policy
from agent_lease_mcp.store import Store


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENT_LEASE_QUALITY_AUTORUN", raising=False)
    repo = make_repo(tmp_path)
    base = git(repo, "rev-parse", "HEAD")
    head = commit(repo, {"src/app.py": "answer = 42\n"})
    settings = Settings(tmp_path / "room" / "room.db", "codex", 1800,
                        task_senders=frozenset({"coordinator", "codex", "claude-code"}))
    store = Store(settings=settings)
    (store.db_path.parent / "human-name").write_text("michal")
    plan = {"repo": str(repo), "base": base, "steps": [
        {"agent": "claude-code", "reviewer": "codex", "text": "TEST ONLY step 1", "allowed": ["src"]},
        {"agent": "claude-code", "reviewer": "codex", "text": "TEST ONLY step 2", "allowed": ["src"]}]}
    draft = store.coordinator_create("codex", plan)
    path = store.db_path.parent / "coordinator.toml"
    path.write_text(f'version=1\nenabled=true\nplans=["{draft["hash"]}"]\n')
    path.chmod(0o600)
    fix_policy(store, repo, agents=("claude-code",))
    write_policy(store, repo)
    for agent in ("codex", "claude-code"):
        store.heartbeat(agent, status="TEST ONLY ready")
    return store, draft, head, path


def inspect(store, draft):
    return store.coordinator_inspect(draft["id"], viewer="codex")


def finish_implementation(store, draft, ordinal, head):
    task = inspect(store, draft)["bindings"][ordinal]["task_id"]
    assert store.lease_next("claude-code") is None  # dispatch never grants write permission
    assert store.approve_fix(task, "claude-code", "michal", "TEST ONLY synthetic approval")
    delivery = store.lease_next("claude-code", start=True)
    assert delivery.message_id == task
    assert store.complete(task, "claude-code", delivery.lease_token, "succeeded", "TEST ONLY Done")
    rid = store.fix_record_result("claude-code", task, head)
    review = store.review_get(rid)
    assert review["author"] == "claude-code" and review["reviewer"] == "codex"
    assert review["base_commit"] == draft["plan"]["base"]
    return task, rid


def complete_quality(store, draft, head, task):
    with store._connect() as con:
        request = con.execute("SELECT * FROM quality_requests WHERE commit_sha=?", (head,)).fetchone()
    assert request and request["state"] == "queued"
    policy = load_policy(store.db_path, draft["plan"]["repo"], verify_pins=False)
    inspection = inspect_repository(draft["plan"]["repo"], head, draft["plan"]["base"],
                                    policy_base=draft["plan"]["base"])
    # Private collector fixtures model a completed runner; no public PASS-import API exists.
    run = store._quality_record_run("coordinator", inspection,
        tuple(observation(c.name) for c in inspection.checks if c.command), execution_id=uuid.uuid4().hex,
        task_id=task, sandbox={"policy_sha256": policy["sha256"]})
    assert run["overall_status"] == "PASS"
    with store._connect() as con:
        con.execute("UPDATE quality_requests SET state='completed',run_id=? WHERE id=?",
                    (run["run_id"], request["id"]))


def test_two_steps_dispatch_review_quality_then_chain_the_commit(fixture):
    store, draft, head, _ = fixture
    assert store._coordinator_sweep() == 1
    first = inspect(store, draft)["bindings"][0]["task_id"]
    assert first and inspect(store, draft)["bindings"][1]["task_id"] is None
    first, rid = finish_implementation(store, draft, 0, head)
    store._coordinator_sweep()
    reviews = [j for j in store.jobs("codex") if j["kind"] == "task"]
    assert len(reviews) == 1 and reviews[0]["agent"] == "coordinator"
    assert f"Review #{rid}" in reviews[0]["text"] and head in reviews[0]["text"]
    delivery = store.lease_next("codex", start=True)
    assert delivery.message_id == reviews[0]["id"]
    assert not [c for c in store.claims() if c.agent == "codex"]
    assert store.complete(delivery.message_id, "codex", delivery.lease_token, "succeeded", "TEST ONLY reviewed")
    store._coordinator_sweep()
    assert len([j for j in store.jobs("codex") if j["kind"] == "task"]) == 1
    store.review_verdict("codex", rid, "approved", head, security="pass", reviewer_findings=[])
    store._coordinator_sweep()
    assert inspect(store, draft)["bindings"][1]["task_id"] is None
    complete_quality(store, draft, head, first)
    store._coordinator_sweep()
    store._coordinator_sweep()
    second = inspect(store, draft)["bindings"][1]["task_id"]
    assert second != first and store.fix_task(second)["base_commit"] == head
    head2 = commit(Path(draft["plan"]["repo"]), {"src/app.py": "answer = 43\n"})
    second, rid2 = finish_implementation(store, draft, 1, head2)
    store._coordinator_sweep()
    store.review_verdict("codex", rid2, "approved", head2, security="pass", reviewer_findings=[])
    store._coordinator_sweep()
    complete_quality(store, draft, head2, second)
    store._coordinator_sweep()
    assert inspect(store, draft)["state"] == "done"
    counts = [len(store.jobs(agent)) for agent in ("codex", "claude-code")]
    restarted = Store(settings=store.settings)
    for _ in range(3):
        restarted._coordinator_sweep()
    assert inspect(restarted, draft)["state"] == "done"
    assert counts == [len(store.jobs(agent)) for agent in ("codex", "claude-code")]


def test_restart_after_send_before_binding_and_retention_do_not_replay(fixture, monkeypatch):
    store, draft, head, _ = fixture
    original = store.send

    def crash(*args, **kwargs):
        original(*args, **kwargs)
        raise OSError("TEST ONLY crash after send")

    monkeypatch.setattr(store, "send", crash)
    store._coordinator_sweep()
    monkeypatch.setattr(store, "send", original)
    assert inspect(store, draft)["bindings"][0]["task_id"] is None
    mid = store.jobs("claude-code")[0]["id"]
    assert store.approve_fix(mid, "claude-code", "michal", "TEST ONLY")
    delivery = store.lease_next("claude-code", start=True)
    assert store.complete(mid, "claude-code", delivery.lease_token, "succeeded", "TEST ONLY")
    # The historical intent can already route author-owned review before task_id was written.
    assert store.review_get(store.fix_record_result("claude-code", mid, head))["reviewer"] == "codex"
    with store._connect() as con:
        con.execute("UPDATE messages SET sent_at=0 WHERE id=?", (mid,))
    store.prune(0)
    restarted = Store(settings=store.settings)
    restarted._coordinator_sweep()
    assert inspect(restarted, draft)["bindings"][0]["task_id"] == mid
    assert len([j for j in restarted.jobs("claude-code") if j["kind"] == "task"]) == 1


def test_concurrent_sweeps_only_send_once(fixture):
    store, draft, _, _ = fixture
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: store._coordinator_sweep(), range(2)))
    assert len([j for j in store.jobs("claude-code") if j["kind"] == "task"]) == 1
    assert inspect(store, draft)["bindings"][0]["task_id"]


@pytest.mark.parametrize("block", ["missing", "disabled", "public", "bad_hash", "identity", "pause", "limit", "unknown"])
def test_no_dispatch_without_policy_identity_availability_or_permission(fixture, block):
    store, draft, _, path = fixture
    if block == "missing":
        path.unlink()
    elif block == "disabled":
        path.write_text(path.read_text().replace("enabled=true", "enabled=false"))
    elif block == "public":
        path.chmod(0o644)
    elif block == "bad_hash":
        path.write_text(f'version=1\nenabled=true\nplans=["{"a" * 64}"]\n')
    elif block == "identity":
        store.settings = replace(store.settings, task_senders=frozenset({"codex", "claude-code"}))
    elif block == "pause":
        store.pause("michal", "TEST ONLY")
    elif block == "limit":
        store.report_limit("claude-code", time.time() + 60, "TEST ONLY")
    else:
        store.report_provider_state("claude-code", "unknown", "TEST ONLY")
    store._coordinator_sweep()
    assert store.jobs("claude-code") == []
    assert inspect(store, draft)["evidence_status"] != "done"


def test_interrupted_quality_is_not_requeued_even_after_creation_crash(fixture, monkeypatch):
    store, draft, head, _ = fixture
    store._coordinator_sweep()
    _, rid = finish_implementation(store, draft, 0, head)
    store._coordinator_sweep()
    store.review_verdict("codex", rid, "approved", head, security="pass", reviewer_findings=[])
    original = store.quality_request

    def crash(*args, **kwargs):
        original(*args, **kwargs)
        raise OSError("TEST ONLY after enqueue")

    monkeypatch.setattr(store, "quality_request", crash)
    store._coordinator_sweep()
    with store._connect() as con:
        assert con.execute("SELECT count(*) FROM coord_checks").fetchone()[0] == 0
        con.execute("UPDATE quality_requests SET state='running'")
    restarted = Store(settings=store.settings)
    restarted._quality_recover_requests()
    restarted._coordinator_sweep()
    restarted._coordinator_sweep()
    assert len(restarted.quality_requests()) == 1
    assert restarted.quality_requests()[0]["state"] == "interrupted"
    assert inspect(restarted, draft)["bindings"][1]["task_id"] is None


def test_policy_revocation_and_uncertain_task_never_create_replacements(fixture):
    store, draft, _, path = fixture
    store._coordinator_sweep()
    mid = inspect(store, draft)["bindings"][0]["task_id"]
    assert store.lease_next("claude-code") is None
    for _ in range(3):
        store._coordinator_sweep()
    assert inspect(store, draft)["evidence_status"] == "needs_review"
    assert len([j for j in store.jobs("claude-code") if j["kind"] == "task"]) == 1
    assert store.jobs("claude-code")[0]["attempts"] == 0
    path.write_text(path.read_text().replace("enabled=true", "enabled=false"))
    store._coordinator_sweep()
    assert not inspect(store, draft)["dispatch_enabled"]
    assert inspect(store, draft)["bindings"][0]["task_id"] == mid


def test_policy_validation_is_fail_closed(fixture):
    store, draft, _, path = fixture
    assert approved_plans(store.db_path) == {draft["hash"]}
    for content in ('version=true\nenabled=true\nplans=[]', 'version=1\nenabled=true\nplans="x"',
                    'version=1\nenabled=true\nplans=[]\nextra=true'):
        path.write_text(content)
        assert approved_plans(store.db_path) == set()


def test_missing_recorded_dispatch_is_held_not_recreated(fixture):
    store, draft, _, _ = fixture
    store._coordinator_sweep()
    mid = inspect(store, draft)["bindings"][0]["task_id"]
    with store._connect() as con:
        con.execute("DELETE FROM messages WHERE id=?", (mid,))
        con.execute("UPDATE coord_steps SET task_id=NULL WHERE plan_id=?", (draft["id"],))
    store._coordinator_sweep()
    with store._connect() as con:
        assert con.execute("SELECT count(*) FROM messages WHERE agent='coordinator'").fetchone()[0] == 0


def test_operator_policy_inside_project_does_not_authorize_dispatch(fixture):
    store, _, _, _ = fixture
    # Separate synthetic room: project-controlled policy files cannot activate their own plan.
    repo = Path(store.db_path.parent.parent / "project")
    nested = Store(settings=replace(store.settings, db_path=repo / "room.db"))
    plan = {"repo": str(repo), "base": git(repo, "rev-parse", "HEAD"), "steps": [
        {"agent": "claude-code", "reviewer": "codex", "text": "TEST ONLY", "allowed": ["src"]}]}
    row = nested.coordinator_create("codex", plan)
    path = repo / "coordinator.toml"
    path.write_text(f'version=1\nenabled=true\nplans=["{row["hash"]}"]')
    path.chmod(0o600)
    nested.heartbeat("claude-code")
    nested._coordinator_sweep()
    assert nested.jobs("claude-code") == []
    assert not nested.coordinator_get(row["id"], viewer="codex")["dispatch_enabled"]
