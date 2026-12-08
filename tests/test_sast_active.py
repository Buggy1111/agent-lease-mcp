"""Bezpečnostní sken v B7 (Michal 8. 12. 2026): Bandit v kroku pokrytí a přijatý dluh od operátora."""

from __future__ import annotations

import hashlib
import os
import sys
import uuid
from dataclasses import replace
from pathlib import Path

import pytest
from test_quality import commit
from test_quality_runner import fixture, write_policy  # noqa: F401
from test_quality_runs import python_project, repo, review, store  # noqa: F401

from agent_lease_mcp import quality_collect
from agent_lease_mcp._quality_runs import CommandObservation, MetricObservation
from agent_lease_mcp.quality import inspect_repository
from agent_lease_mcp.quality_runner import SetupRequired, load_policy

TOOLS_SITE = os.environ.get("AGENT_LEASE_TOOLS_SITE", str(Path.home() / ".local/share/agent-lease/quality-tools-20261208/site"))


@pytest.mark.skipif(not Path(TOOLS_SITE, "bandit").is_dir(), reason="operator-pinned Bandit tools tree is absent")
def test_bandit_counts_project_findings_and_ignores_nosec(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(TOOLS_SITE)
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    risky = "import subprocess\n\ndef run(cmd):\n    return subprocess.call(cmd, shell=True)  # nosec TEST ONLY\n"
    (tmp_path / "src" / "app.py").write_text(risky)
    (tmp_path / "tests" / "test_app.py").write_text(risky)  # hiding code in tests must not narrow the scan
    (tmp_path / "src" / "clean.py").write_text("answer = 42\n")
    (tmp_path / "src" / "huge.py").write_text("#" * (1024**2 + 1))
    (tmp_path / "src" / "broken.py").write_text("def (:\n")
    metric = quality_collect.sast_metric(tmp_path)
    assert metric == {"sast_known": 3, "sast_unknown": 2, "sast_review": 2}


def test_missing_bandit_is_recorded_as_unknown(tmp_path, monkeypatch):
    for name in ("bandit", "bandit.core"):
        monkeypatch.setitem(sys.modules, name, None)  # ImportError, even after an earlier real import
    monkeypatch.setattr(quality_collect, "crap_metric", lambda report, source: {})
    (tmp_path / "coverage.json").write_text('{"files": {}, "totals": {"covered_lines": 1, "num_statements": 1}}')
    metric = quality_collect.collect(tmp_path, tmp_path)
    assert (metric["covered"], metric["sast_known"], metric["sast_unknown"], metric["sast_review"]) == (1, 0, 1, 0)


@pytest.mark.parametrize("toml,ok", [("54", 54), ("0", 0), ("-1", None), ("true", None), ('"5"', None)])
def test_operator_accepted_sast_debt_is_validated(fixture, toml, ok):  # noqa: F811
    project, room = fixture
    path = write_policy(room, project)
    path.write_text(path.read_text().replace("timeout_seconds", f"sast_accepted_review={toml}\ntimeout_seconds", 1))
    if ok is not None:
        assert load_policy(room.db_path, str(project))["sast_accepted"] == ok
    else:
        with pytest.raises(SetupRequired):
            load_policy(room.db_path, str(project))


@pytest.mark.parametrize("accepted,found,expected", [
    (5, 5, "PASS"), (5, 6, "REVIEW"), (0, 1, "REVIEW"), ("x", 1, "REVIEW"),
    (None, 1, "PASS"),        # policy without the key: scanning not expected (older runs)
    (5, None, "REVIEW"),      # expected but no scan result: fail closed
    (5, "unknown", "REVIEW")])  # a file the scan could not read: fail closed
def test_security_review_only_above_accepted_findings(store, repo, accepted, found, expected):  # noqa: F811
    from test_quality import CONFIG
    python_project(repo, CONFIG + '\n[checks.coverage]\ncommand=["python","coverage.py"]\n')
    plan = inspect_repository(repo, commit(repo, {"src/app.py": "answer = 42\n"}))
    review(store, plan)
    extra = ({} if found is None else {"sast_known": 3, "sast_unknown": 1, "sast_review": 0} if found == "unknown"
             else {"sast_known": 3, "sast_review": found})
    metric = MetricObservation("coverage.py", 90, 100, **extra)
    outcomes = tuple(replace(CommandObservation(c.name, 0, False, 20, 0, hashlib.sha256(b"").hexdigest()),
                             metrics=metric if c.name == "coverage" else None) for c in plan.checks if c.command)
    sandbox = {} if accepted is None else {"sast_accepted_review": accepted}
    run = store._quality_record_run("codex", plan, outcomes, execution_id=uuid.uuid4().hex, sandbox=sandbox)
    assert run["checks"]["security"]["status"] == expected
    if accepted is not None and type(found) is int:
        assert f"Bandit {found} findings" in run["checks"]["security"]["value"]


def test_scan_never_upgrades_a_rejected_review(store, repo):  # noqa: F811
    from test_quality import CONFIG
    python_project(repo, CONFIG + '\n[checks.coverage]\ncommand=["python","coverage.py"]\n')
    plan = inspect_repository(repo, commit(repo, {"src/app.py": "answer = 42\n"}))
    review(store, plan, security="fail")
    metric = MetricObservation("coverage.py", 90, 100, sast_known=3, sast_review=0)
    outcomes = tuple(replace(CommandObservation(c.name, 0, False, 20, 0, hashlib.sha256(b"").hexdigest()),
                             metrics=metric if c.name == "coverage" else None) for c in plan.checks if c.command)
    run = store._quality_record_run("codex", plan, outcomes, execution_id=uuid.uuid4().hex,
                                    sandbox={"sast_accepted_review": 10})
    assert run["checks"]["security"]["status"] == "FAIL"
