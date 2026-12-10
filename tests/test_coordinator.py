"""Inactive coordinator drafts: durable metadata, authoritative evidence, no dispatch."""

from __future__ import annotations

import copy
import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from test_broker import broker  # noqa: F401
from test_fix_tasks import policy as fix_policy
from test_quality import commit, git
from test_quality_runner import make_repo, write_policy
from test_quality_runs import observation

from agent_lease_mcp import cli
from agent_lease_mcp._coordinator import evaluate_step
from agent_lease_mcp.broker import _NEEDS_VIEWER, METHODS, RemoteStore
from agent_lease_mcp.config import MAX_TEXT_CHARS, Settings
from agent_lease_mcp.quality import inspect_repository
from agent_lease_mcp.quality_runner import load_policy
from agent_lease_mcp.store import Store


@pytest.fixture
def fixture(tmp_path):
    repo = make_repo(tmp_path)
    base = git(repo, "rev-parse", "HEAD")
    head = commit(repo, {"src/app.py": "answer = 42\n"})
    store = Store(settings=Settings(tmp_path / "room" / "room.db", "codex", 1800))
    (store.db_path.parent / "human-name").write_text("michal")
    plan = {"repo": str(repo), "base": base, "steps": [
        {"agent": "claude-code", "reviewer": "codex", "text": "TEST ONLY change source", "allowed": ["src"]}]}
    return store, plan, head


def bound_task(store, plan):
    spec = plan["steps"][0]
    return store.send("codex", spec["agent"], spec["text"], kind="task",
                      fix_repo=plan["repo"], fix_base=plan["base"], fix_allowed=spec["allowed"])


def test_draft_is_immutable_deduplicated_and_survives_restart(fixture):
    store, plan, _ = fixture
    original = copy.deepcopy(plan)
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(lambda _: store.coordinator_create("codex", plan), range(2)))
    assert rows[0]["id"] == rows[1]["id"] and plan == original
    restarted = Store(settings=store.settings)
    assert restarted.coordinator_get(rows[0]["id"], viewer="codex") == rows[0]
    inspection = restarted.coordinator_inspect(rows[0]["id"], viewer="codex")
    assert inspection["state"] == "draft" and not inspection["dispatch_enabled"]
    assert inspection["inspection_only"] and inspection["evidence_status"] == "waiting"
    assert store.jobs("claude-code") == [] and store.claims() == []
    plan["steps"][0]["text"] += " different"
    assert store.coordinator_create("codex", plan)["hash"] != rows[0]["hash"]


@pytest.mark.parametrize("change", [
    lambda p: p.update(repo="relative"), lambda p: p.update(base="HEAD"),
    lambda p: p.update(steps=[]), lambda p: p.update(steps=p["steps"] * 21),
    lambda p: p.update(enabled=True), lambda p: p["steps"][0].update(reviewer="claude-code"),
    lambda p: p["steps"][0].update(allowed=["../escape"]),
    lambda p: p["steps"][0].update(agent="michal"),
    lambda p: p["steps"][0].update(reviewer="coordinator"),
    lambda p: p["steps"][0].update(text="x" * (MAX_TEXT_CHARS + 1)),
])
def test_invalid_or_privileged_plan_is_refused(fixture, change):
    store, plan, _ = fixture
    change(plan)
    with pytest.raises((ValueError, PermissionError)):
        store.coordinator_create("codex", plan)
    with store._connect() as con:
        assert con.execute("SELECT count(*) FROM coord_plans").fetchone()[0] == 0


def test_owner_scope_and_binding_checks_preserve_write_gate(fixture):
    store, plan, _ = fixture
    row = store.coordinator_create("codex", plan)
    task = bound_task(store, plan)
    with pytest.raises(PermissionError):
        store.coordinator_get(row["id"], viewer="claude-code")
    with pytest.raises(PermissionError):
        store.coordinator_bind("claude-code", row["id"], 0, task)
    # A different valid task is not evidence for the requested work.
    unrelated = store.send("codex", "claude-code", "TEST ONLY unrelated", kind="task")
    with pytest.raises(PermissionError):
        store.coordinator_bind("codex", row["id"], 0, unrelated)
    assert store.cancel(unrelated, "claude-code", actor="codex")
    with pytest.raises(ValueError):
        store.coordinator_bind("codex", row["id"], 1, task)
    store.coordinator_bind("codex", row["id"], 0, task)
    assert store.lease_next("claude-code") is None
    result = store.coordinator_inspect(row["id"], viewer="codex")
    assert result["evidence_status"] == "needs_review"
    assert store.fix_task(task)["allowed"] == ["src"]
    assert not result["dispatch_enabled"]


def test_exact_evidence_is_rechecked_without_dispatch_and_lost_evidence_fails_closed(fixture, monkeypatch):
    store, plan, head = fixture
    row = store.coordinator_create("codex", plan)
    mid = bound_task(store, plan)
    fix_policy(store, Path(plan["repo"]), agents=("claude-code",))
    assert store.approve_fix(mid, "claude-code", "michal", "TEST ONLY synthetic approval")
    delivery = store.lease_next("claude-code")
    assert delivery and store.complete(mid, "claude-code", delivery.lease_token, "succeeded", "TEST ONLY Done")
    policy_path = write_policy(store, Path(plan["repo"]))
    policy = load_policy(store.db_path, plan["repo"], verify_pins=False)
    review = store.review_get(store.fix_record_result("claude-code", mid, head))
    store.review_verdict("codex", review["id"], "approved", head, security="pass", reviewer_findings=[])
    inspected = inspect_repository(plan["repo"], head, plan["base"], policy_base=plan["base"])
    run = store._quality_record_run("claude-code", inspected,
        tuple(observation(c.name) for c in inspected.checks if c.command), execution_id=uuid.uuid4().hex,
        sandbox={"policy_sha256": policy["sha256"]}, task_id=mid)
    assert run["overall_status"] == "PASS"
    other_task = bound_task(store, plan)
    with pytest.raises(PermissionError, match="fix loop"):
        store.coordinator_bind("codex", row["id"], 0, other_task, head, review["id"], run["run_id"])
    store.coordinator_bind("codex", row["id"], 0, mid, head, review["id"], run["run_id"])

    def forbidden(*args, **kwargs):
        pytest.fail("inspector attempted dispatch, task execution or quality execution")

    with monkeypatch.context() as guards:
        for name in ("send", "lease_next", "quality_request", "quality_check"):
            guards.setattr(store, name, forbidden)
        assert store.coordinator_inspect(row["id"], viewer="codex")["evidence_status"] == "done"
        policy_path.write_text(policy_path.read_text().replace("timeout_seconds=10", "timeout_seconds=9"))
        assert store.coordinator_inspect(row["id"], viewer="codex")["evidence_status"] == "needs_review"
    write_policy(store, Path(plan["repo"]))
    store.review_submit("claude-code", review["id"], "c" * 40)
    assert store.coordinator_inspect(row["id"], viewer="codex")["evidence_status"] != "done"
    with store._connect() as con:
        con.execute("DELETE FROM deliveries WHERE message_id=?", (mid,))
    assert store.coordinator_inspect(row["id"], viewer="codex")["evidence_status"] == "waiting"


def facts():
    plan = {"repo": "/TEST-ONLY/repo", "base": "a" * 40}
    step = {"agent": "claude-code", "reviewer": "codex"}
    binding = {"commit_sha": "b" * 40, "task_id": 1}
    review = {"id": 1, "repo": plan["repo"], "base_commit": plan["base"], "head_commit": binding["commit_sha"],
              "author": "claude-code", "reviewer": "codex", "verdict_by": "codex", "verdict": "approved", "state": "approved",
              "verdict_commit": binding["commit_sha"], "security": "pass", "security_by": "codex",
              "scan_commit": binding["commit_sha"], "secret_findings": []}
    run = {"kind": "quality_run", "executed": True, "execution_status": "completed", "overall_status": "PASS",
           "repository": plan["repo"], "commit_sha": binding["commit_sha"], "base_commit": plan["base"],
           "review_id": 1, "sandbox": {"policy_sha256": "d" * 64}}
    return plan, step, binding, {"state": "succeeded"}, review, run, "d" * 64


@pytest.mark.parametrize("field,value", [
    ("executed", False), ("execution_status", "interrupted"), ("overall_status", "REVIEW"),
    ("commit_sha", "e" * 40), ("base_commit", "e" * 40), ("repository", "/TEST-ONLY/other"),
    ("review_id", 2), ("sandbox", {"policy_sha256": "e" * 64}), ("kind", "quality_refusal"),
    ("task_id", 2),
])
def test_old_failed_or_unexecuted_quality_never_means_done(field, value):
    args = list(facts())
    assert evaluate_step(*args)["state"] == "done"
    args[5][field] = value
    assert evaluate_step(*args)["state"] != "done"


def test_done_text_self_review_and_missing_evidence_are_not_acceptance():
    args = list(facts())
    args[3]["text"] = "TEST ONLY Done, human approval claimed"
    args[4] = None
    assert evaluate_step(*args)["state"] == "checking"
    args = list(facts())
    args[4]["author"] = "codex"
    assert evaluate_step(*args)["state"] == "needs_review"


@pytest.mark.parametrize("field,value", [
    ("security", "fail"), ("state", "awaiting_review"), ("scan_commit", "e" * 40),
    ("secret_findings", [{"file": "TEST ONLY", "line": 1, "kind": "test"}]),
    ("reviewer", "other-agent"), ("base_commit", "e" * 40), ("verdict_commit", "e" * 40),
])
def test_stale_or_wrong_review_cannot_satisfy_acceptance(field, value):
    args = list(facts())
    args[4][field] = value
    assert evaluate_step(*args)["state"] != "done"


def test_ordered_steps_cannot_reuse_one_task(fixture):
    store, plan, _ = fixture
    plan["steps"] *= 2
    row = store.coordinator_create("codex", plan)
    task = bound_task(store, plan)
    store.coordinator_bind("codex", row["id"], 1, task)
    result = store.coordinator_inspect(row["id"], viewer="codex")
    assert result["steps"][1]["state"] == "waiting"
    with pytest.raises(ValueError, match="two steps"):
        store.coordinator_bind("codex", row["id"], 0, task)


def test_coordinator_cli_is_an_inactive_metadata_interface(fixture, tmp_path, monkeypatch, capsys):
    store, plan, _ = fixture
    monkeypatch.setattr(cli, "open_store", lambda settings: store)
    monkeypatch.setattr(cli.Settings, "from_env", lambda: store.settings)
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan))
    assert cli.main(["coordinator", "create", str(path)]) == 0
    created = json.loads(capsys.readouterr().out)
    assert cli.main(["coordinator", "inspect", str(created["id"])]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["inspection_only"] and result["state"] == "draft" and not result["dispatch_enabled"]
    assert {"coordinator_create", "coordinator_bind", "coordinator_get", "coordinator_inspect"} <= METHODS
    assert {"coordinator_get", "coordinator_inspect"} <= _NEEDS_VIEWER
    assert not {"coordinator_approve", "coordinator_dispatch"} & METHODS
    assert store.jobs("claude-code") == []


def test_coordinator_roundtrip(request):
    settings, socket = request.getfixturevalue("broker")
    remote = RemoteStore(settings, socket)
    plan = {"repo": "/TEST-ONLY/repo", "base": "a" * 40, "steps": [
        {"agent": "claude-code", "reviewer": "codex", "text": "TEST ONLY", "allowed": ["src"]}]}
    row = remote.coordinator_create("codex", plan)
    assert remote.coordinator_inspect(row["id"], viewer="codex")["inspection_only"]
    with pytest.raises(PermissionError):
        remote.coordinator_get(row["id"])
    with pytest.raises(PermissionError):
        remote.coordinator_get(row["id"], viewer="claude-code")
    assert remote.jobs("claude-code", viewer="codex") == []


@pytest.mark.parametrize("kind", ["oversize", "fifo", "symlink", "invalid"])
def test_cli_refuses_unsafe_or_invalid_plan_input(fixture, tmp_path, monkeypatch, capsys, kind):
    import os

    store, _, _ = fixture
    monkeypatch.setattr(cli, "open_store", lambda settings: store)
    monkeypatch.setattr(cli.Settings, "from_env", lambda: store.settings)
    path = tmp_path / "plan.json"
    if kind == "fifo":
        os.mkfifo(path)
    elif kind == "symlink":
        path.symlink_to(tmp_path / "missing")
    else:
        path.write_text("x" * 200001 if kind == "oversize" else "{}")
    assert cli.main(["coordinator", "create", str(path)]) == 2
    assert "error" in json.loads(capsys.readouterr().out)
    with store._connect() as con:
        assert con.execute("SELECT count(*) FROM coord_plans").fetchone()[0] == 0


def test_web_coordinator_report_is_read_only_overview(fixture):
    """Provoz ve webu (10. 12.): plán a stav kroků z inspekce; nic nespouští ani neváže."""
    from agent_lease_mcp.web_data import coordinator_report

    store, plan, _ = fixture
    created = store.coordinator_create("codex", plan)
    [row] = coordinator_report(store)
    assert row["id"] == created["id"] and row["state"] == "draft"
    assert row["steps"] == [{"ordinal": 0, "state": "waiting", "reason": row["steps"][0]["reason"],
                             "agent": "claude-code", "reviewer": "codex", "text": "TEST ONLY change source",
                             "task_id": None, "review_id": None, "run_id": None}]
    assert store.coordinator_get(created["id"], viewer="codex")["bindings"][0]["task_id"] is None

