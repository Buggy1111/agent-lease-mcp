"""Bezpečnostní sken v B7 (Michal 8. 12. 2026): Bandit v kroku pokrytí a přijatý dluh od operátora."""

from __future__ import annotations

import functools
import hashlib
import os
import subprocess
import sys
import uuid
from dataclasses import replace
from pathlib import Path

import pytest
from test_quality import commit
from test_quality_runner import fixture, write_policy  # noqa: F401
from test_quality_runs import python_project, repo, review, store  # noqa: F401

from agent_lease_mcp import quality_collect
from agent_lease_mcp._quality_runs import CommandObservation, MetricObservation, _sast
from agent_lease_mcp.quality import inspect_repository
from agent_lease_mcp.quality_runner import SetupRequired, load_policy, sandbox_evidence

TOOLS_SITE = Path(os.environ.get("AGENT_LEASE_TOOLS_SITE",
                                 Path.home() / ".local/share/agent-lease/quality-tools-20261208/site"))
needs_bandit = pytest.mark.skipif(not (TOOLS_SITE / "bandit").is_dir(), reason="operator-pinned Bandit tools tree is absent")
RISKY = "import subprocess\n\ndef run(cmd):\n    return subprocess.call(cmd, shell=True)  # nosec TEST ONLY\n"


@pytest.fixture
def pinned(monkeypatch):
    monkeypatch.setattr(quality_collect, "TOOLS_SITE", TOOLS_SITE)
    monkeypatch.syspath_prepend(str(TOOLS_SITE))


@needs_bandit
def test_bandit_counts_project_findings_and_ignores_nosec(tmp_path, pinned):
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "app.py").write_text(RISKY)
    (tmp_path / "tests" / "test_app.py").write_text(RISKY)  # hiding code in tests must not narrow the scan
    (tmp_path / "src" / "clean.py").write_text("answer = 42\n")
    (tmp_path / "src" / "huge.py").write_text("#" * (1024**2 + 1))
    (tmp_path / "src" / "broken.py").write_text("def (:\n")
    (tmp_path / "src" / "gui.pyw").write_text(RISKY)  # Bandit scans .pyw by default
    metric = quality_collect.sast_metric(tmp_path)
    assert metric == {"sast_scanned": True, "sast_known": 4, "sast_unknown": 2, "sast_review": 3}


@needs_bandit
def test_entry_point_cache_under_project_home_is_never_used(tmp_path):
    """Review #107 P1: the project shares HOME; stevedore must not use a cache it could write.

    A fresh process, as in the sandbox: Bandit builds its rule set when first imported.
    """
    project_cache = tmp_path / "project-cache"
    (project_cache / "python-entrypoints").mkdir(parents=True)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text(RISKY)
    code = ("import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import quality_collect as q;"
            "q.TOOLS_SITE = Path(sys.argv[2]); print(q.sast_metric(Path(sys.argv[3]))['sast_review'])")
    result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", code,
                             str(Path(quality_collect.__file__).parent), str(TOOLS_SITE), str(tmp_path / "src")],
                            env={"PATH": os.defpath, "HOME": str(tmp_path), "XDG_CACHE_HOME": str(project_cache)},
                            capture_output=True, text=True, timeout=120, check=True)
    assert result.stdout.strip() == "1"
    assert list((project_cache / "python-entrypoints").iterdir()) == []


@needs_bandit
def test_rule_set_differing_from_pinned_distribution_is_unknown(tmp_path, pinned, monkeypatch):
    from bandit.core import extension_loader
    monkeypatch.setattr(extension_loader.MANAGER, "plugins", extension_loader.MANAGER.plugins[1:])
    (tmp_path / "app.py").write_text(RISKY)
    with pytest.raises(RuntimeError):
        quality_collect.sast_metric(tmp_path)


@needs_bandit
def test_blacklist_that_failed_to_load_is_unknown(tmp_path, pinned, monkeypatch):
    """Review #107: stevedore drops a blacklist that fails to load; declared is not loaded."""
    from bandit.core import extension_loader
    monkeypatch.setattr(extension_loader.MANAGER.blacklists_mgr, "extensions",
                        list(extension_loader.MANAGER.blacklists_mgr)[1:])
    (tmp_path / "app.py").write_text(RISKY)
    with pytest.raises(RuntimeError):
        quality_collect.sast_metric(tmp_path)


@needs_bandit
def test_crashing_rule_makes_the_scan_incomplete(tmp_path, pinned, monkeypatch):
    """Review #107 P2: Bandit only logs a crashing rule; that must not read as a clean scan."""
    from bandit.core import extension_loader
    ext = extension_loader.MANAGER.plugins_by_id["B602"]

    @functools.wraps(ext.plugin)
    def crash(*args, **kwargs):
        raise RuntimeError("TEST ONLY rule crash")

    monkeypatch.setattr(ext, "plugin", crash)
    (tmp_path / "app.py").write_text(RISKY)
    assert quality_collect.sast_metric(tmp_path)["sast_unknown"] >= 1


def test_missing_bandit_is_recorded_as_unknown(tmp_path, monkeypatch):
    for name in ("stevedore", "bandit", "bandit.core"):
        monkeypatch.setitem(sys.modules, name, None)  # ImportError, even after an earlier real import
    monkeypatch.setattr(quality_collect, "crap_metric", lambda report, source: {})
    (tmp_path / "coverage.json").write_text('{"files": {}, "totals": {"covered_lines": 1, "num_statements": 1}}')
    metric = quality_collect.collect(tmp_path, tmp_path)
    assert (metric["covered"], metric["sast_scanned"], metric["sast_unknown"]) == (1, False, 1)


def test_python_in_a_js_configured_project_is_still_scanned(tmp_path, monkeypatch):
    """Review #107 P2: the project's language choice must not drop its Python from the scan."""
    monkeypatch.setattr(quality_collect, "sast_metric", lambda source: {"sast_scanned": True, "sast_known": 1,
                                                                         "sast_unknown": 0, "sast_review": 4})
    (tmp_path / "coverage").mkdir()
    (tmp_path / "coverage" / "coverage-summary.json").write_text('{"total": {"lines": {"covered": 1, "total": 1}}}')
    metric = quality_collect.collect(tmp_path, tmp_path)
    assert metric["format"] == "istanbul" and metric["sast_review"] == 4
    evidence = {"language": "javascript", "sandbox": {"sast_accepted_review": 1},
                "observations": [{"check": "coverage", "exit_code": 0, "metrics": metric}]}
    assert _sast(evidence) == (4, 1)


@pytest.mark.parametrize("toml,ok", [(None, None), ("54", 54), ("0", 0), ("-1", "err"), ("true", "err"), ('"5"', "err")])
def test_operator_accepted_sast_debt_is_validated(fixture, toml, ok):  # noqa: F811
    project, room = fixture
    path = write_policy(room, project)
    if toml is not None:
        path.write_text(path.read_text().replace("timeout_seconds", f"sast_accepted_review={toml}\ntimeout_seconds", 1))
    if ok == "err":
        with pytest.raises(SetupRequired):
            load_policy(room.db_path, str(project))
    else:
        assert load_policy(room.db_path, str(project))["sast_accepted"] == ok


def _record(store, repo, *, metric_extra=None, sandbox=None, security="pass"):  # noqa: F811
    from test_quality import CONFIG
    python_project(repo, CONFIG + '\n[checks.coverage]\ncommand=["python","coverage.py"]\n')
    plan = inspect_repository(repo, commit(repo, {"src/app.py": "answer = 42\n"}))
    review(store, plan, security=security)
    metric = MetricObservation("coverage.py", 90, 100, **(metric_extra or {}))
    outcomes = tuple(replace(CommandObservation(c.name, 0, False, 20, 0, hashlib.sha256(b"").hexdigest()),
                             metrics=metric if c.name == "coverage" else None) for c in plan.checks if c.command)
    return store._quality_record_run("codex", plan, outcomes, execution_id=uuid.uuid4().hex, sandbox=sandbox or {})


@pytest.mark.parametrize("toml,expected", [(None, "PASS"), ("0", "REVIEW")])
def test_policy_to_evidence_to_status_keeps_absent_and_zero_apart(store, repo, toml, expected):  # noqa: F811
    """Review #107 P2: a policy without the key keeps B6-only behaviour; explicit 0 turns the scan on."""
    for n in ("1", "2"):  # the policy pins a base commit (HEAD^)
        commit(repo, {"base.txt": n})
    path = write_policy(store, repo)
    if toml is not None:
        path.write_text(path.read_text().replace("timeout_seconds", f"sast_accepted_review={toml}\ntimeout_seconds", 1))
    evidence = sandbox_evidence(load_policy(store.db_path, str(repo)), {"memory": 1})
    assert ("sast_accepted_review" in evidence) is (toml is not None)
    assert _record(store, repo, sandbox=evidence)["checks"]["security"]["status"] == expected


SCANNED = {"sast_scanned": True, "sast_known": 3}


@pytest.mark.parametrize("accepted,extra,expected", [
    (5, {**SCANNED, "sast_review": 5}, "PASS"), (5, {**SCANNED, "sast_review": 6}, "REVIEW"),
    (0, {**SCANNED, "sast_review": 1}, "REVIEW"), ("x", {**SCANNED, "sast_review": 1}, "REVIEW"),
    (0, {"sast_scanned": True}, "PASS"),                       # no Python at all is a clean scan
    (None, {**SCANNED, "sast_review": 1}, "PASS"),             # policy without the key: scan off
    (5, None, "REVIEW"),                                       # expected but no scan result
    (5, {"sast_known": 3}, "REVIEW"),                          # counts without a completed scan
    (5, {**SCANNED, "sast_unknown": 1}, "REVIEW")])            # a file or rule the scan could not finish
def test_security_review_only_above_accepted_findings(store, repo, accepted, extra, expected):  # noqa: F811
    sandbox = {} if accepted is None else {"sast_accepted_review": accepted}
    run = _record(store, repo, metric_extra=extra, sandbox=sandbox)
    assert run["checks"]["security"]["status"] == expected
    if accepted is not None and expected == "PASS":
        assert f"Bandit {extra.get('sast_review', 0)} findings" in run["checks"]["security"]["value"]


def test_scan_never_upgrades_a_rejected_review(store, repo):  # noqa: F811
    run = _record(store, repo, metric_extra={**SCANNED, "sast_review": 0}, sandbox={"sast_accepted_review": 10},
                  security="fail")
    assert run["checks"]["security"]["status"] == "FAIL"


def test_repository_limits_override_the_shared_debt(fixture):  # noqa: F811
    """Dluh jednoho projektu nesmí omlouvat nálezy v jiném."""
    project, room = fixture
    path = write_policy(room, project)
    shared = path.read_text().replace("timeout_seconds", "crap_accepted_review=45\nsast_accepted_review=68\ntimeout_seconds", 1)
    path.write_text(shared)
    assert load_policy(room.db_path, str(project))["sast_accepted"] == 68
    path.write_text(shared + f'\n[repository_limits."{project}"]\ncrap_accepted_review=0\nsast_accepted_review=0\n')
    policy = load_policy(room.db_path, str(project))
    assert (policy["crap_accepted"], policy["sast_accepted"]) == (0, 0)
    # koncové lomítko nesmí tiše vypnout sken (review #139)
    path.write_text(path.read_text().replace(f'limits."{project}"', f'limits."{project}/"').replace("sast_accepted_review=68\n", ""))
    assert load_policy(room.db_path, str(project))["sast_accepted"] == 0
    for bad in (f'[repository_limits."{project}"]\n[repository_limits."{project}/"]\n',
                f'[repository_limits."{project}"]\nsast_accepted_review=-1\n', f'[repository_limits."{project}"]\nother=1\n',
                '[repository_limits."/not/listed"]\nsast_accepted_review=0\n'):
        path.write_text(shared + "\n" + bad)
        with pytest.raises(SetupRequired):
            load_policy(room.db_path, str(project))
