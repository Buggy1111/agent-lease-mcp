"""CRAP aktivně (Michal 3. 12. 2026): jeden běh testů pod měřením a přijatý dluh od operátora."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import replace
from types import SimpleNamespace

import pytest
from test_quality import commit
from test_quality_runner import fixture, write_policy  # noqa: F401
from test_quality_runs import python_project, repo, review, store  # noqa: F401

from agent_lease_mcp._quality_runs import CommandObservation, MetricObservation
from agent_lease_mcp.quality import inspect_repository
from agent_lease_mcp.quality_runner import SetupRequired, load_policy, run_checks

METRIC = MetricObservation("coverage.py", 80, 100, 10, 0, 3, 72000)


def _run(names_commands):
    calls = []

    def run_one(command, collect, name):
        calls.append((tuple(command), collect, name))
        return CommandObservation(name, 0, False, 5, 0, "a" * 64, metrics=METRIC if collect else None)

    commands = [SimpleNamespace(name=n, command=c) for n, c in names_commands]
    return run_checks(commands, lambda: True, run_one), calls


def test_same_tests_and_coverage_command_runs_once_under_measurement():
    pipeline = ("python", "coverage_pipeline.py")
    observations, calls = _run([("tests", pipeline), ("lint", ("python", "-m", "ruff")), ("coverage", pipeline)])
    assert calls == [(pipeline, True, "coverage"), (("python", "-m", "ruff"), False, "lint")]
    by = {o.check: o for o in observations}
    assert by["tests"].metrics is None and by["coverage"].metrics == METRIC
    assert by["tests"].exit_code == by["coverage"].exit_code == 0


def test_different_commands_keep_separate_runs():
    observations, calls = _run([("tests", ("python", "-m", "pytest")), ("coverage", ("python", "cov.py"))])
    assert [c[2] for c in calls] == ["tests", "coverage"] and calls[0][1] is False
    assert {o.check for o in observations} == {"tests", "coverage"}


def test_failing_shared_run_fails_both_checks():
    pipeline = ("python", "coverage_pipeline.py")

    def run_one(command, collect, name):
        return CommandObservation(name, 1, False, 5, 0, "a" * 64)

    commands = [SimpleNamespace(name="tests", command=pipeline), SimpleNamespace(name="coverage", command=pipeline)]
    assert [o.exit_code for o in run_checks(commands, lambda: True, run_one)] == [1, 1]


@pytest.mark.parametrize("toml,ok", [("40", 40), ("0", 0), ("-1", None), ("true", None), ('"40"', None),
                                     ("10001", None)])
def test_operator_accepted_crap_debt_is_validated(fixture, toml, ok):  # noqa: F811
    project, room = fixture
    path = write_policy(room, project)
    path.write_text(path.read_text().replace("timeout_seconds", f"crap_accepted_review={toml}\ntimeout_seconds", 1))
    if ok is not None:
        assert load_policy(room.db_path, str(project))["crap_accepted"] == ok
    else:
        with pytest.raises(SetupRequired):
            load_policy(room.db_path, str(project))


@pytest.mark.parametrize("accepted,high,expected", [
    (40, 40, "PASS"), (40, 41, "REVIEW"), (0, 1, "REVIEW"), (None, 1, "REVIEW"), ("x", 1, "REVIEW")])
def test_crap_review_only_above_accepted_debt(store, repo, accepted, high, expected):  # noqa: F811
    from test_quality import CONFIG
    python_project(repo, CONFIG + '\n[checks.coverage]\ncommand=["python","coverage.py"]\n')
    plan = inspect_repository(repo, commit(repo, {"src/app.py": "answer = 42\n"}))
    review(store, plan)
    metric = MetricObservation("coverage.py", 90, 100, 50, 0, high, 72000)
    outcomes = tuple(replace(CommandObservation(c.name, 0, False, 20, 0, hashlib.sha256(b"").hexdigest()),
                             metrics=metric if c.name == "coverage" else None) for c in plan.checks if c.command)
    sandbox = {} if accepted is None else {"crap_accepted_review": accepted}
    run = store._quality_record_run("codex", plan, outcomes, execution_id=uuid.uuid4().hex, sandbox=sandbox)
    assert run["checks"]["crap"]["status"] == expected
    if expected == "PASS":
        assert "40 accepted" in run["checks"]["crap"]["value"]


def test_script_run_by_a_check_is_a_guarded_policy_path(repo):  # noqa: F811
    """Review #92: oslabení wrapperu testů (scripts/coverage_pipeline.py) musí vyžádat lidské schválení."""
    from test_quality import CONFIG
    python_project(repo, CONFIG + '\n[checks.coverage]\ncommand=["python","scripts/run.py"]\n')
    base = commit(repo, {"scripts/run.py": "import pytest,sys\nsys.exit(pytest.main(['-q']))\n"})
    head = commit(repo, {"scripts/run.py": "raise SystemExit(0)  # TEST ONLY weakened\n"})
    plan = inspect_repository(repo, head, policy_base=base)
    assert "scripts/run.py" in plan.policy_paths and not plan.problems
    other = commit(repo, {"src/app.py": "answer = 42  # TEST ONLY\n"})
    assert inspect_repository(repo, other, policy_base=head).policy_paths == ()


@pytest.mark.parametrize("arg", ["scripts/run.py", "./scripts/run.py", "scripts//run.py"])
def test_script_path_forms_are_all_guarded(repo, arg):  # noqa: F811
    """Security review #92: ./ ani zdvojené lomítko nesmí obejít ochranu spouštěného souboru."""
    from test_quality import CONFIG
    python_project(repo, CONFIG + f'\n[checks.coverage]\ncommand=["python","{arg}"]\n')
    base = commit(repo, {"scripts/run.py": "import pytest,sys\nsys.exit(pytest.main(['-q']))\n"})
    head = commit(repo, {"scripts/run.py": "raise SystemExit(0)  # TEST ONLY weakened\n"})
    assert "scripts/run.py" in inspect_repository(repo, head, policy_base=base).policy_paths


def test_code_directories_given_to_linters_are_not_guarded(repo):  # noqa: F811
    from test_quality import CONFIG
    python_project(repo, CONFIG)
    base = commit(repo, {"src/app.py": "answer = 41\n"})
    head = commit(repo, {"src/app.py": "answer = 42  # TEST ONLY\n"})
    assert inspect_repository(repo, head, policy_base=base).policy_paths == ()


def test_file_run_by_a_package_json_script_is_guarded(repo):  # noqa: F811
    """Security review #92: `npm run test` → `node run-tests.js`; oslabení run-tests.js vyžádá schválení."""
    import json
    package = {"scripts": {"test": "node ./run-tests.js --ci", "lint": "lint", "build": "build"}}
    base = commit(repo, {"package.json": json.dumps(package), "package-lock.json": "fixture",
                         "run-tests.js": "require('./tests')\n"})
    head = commit(repo, {"run-tests.js": "process.exit(0) // TEST ONLY weakened\n"})
    assert "run-tests.js" in inspect_repository(repo, head, policy_base=base).policy_paths


@pytest.mark.parametrize("body", ["node ./run-tests.js;", "node ./run-tests.js&&echo done",
                                  "FOO=1 node run-tests.js | cat", "(node run-tests.js)", "node 'run-tests.js"])
def test_shell_operators_in_npm_scripts_do_not_hide_the_wrapper(repo, body):  # noqa: F811
    """Review #92 (Nox): operátory přilepené k argumentu nesmí obejít ochranu spouštěného souboru."""
    import json
    package = {"scripts": {"test": body, "lint": "lint", "build": "build"}}
    base = commit(repo, {"package.json": json.dumps(package), "package-lock.json": "fixture",
                         "run-tests.js": "require('./tests')\n"})
    head = commit(repo, {"run-tests.js": "process.exit(0) // TEST ONLY weakened\n"})
    assert "run-tests.js" in inspect_repository(repo, head, policy_base=base).policy_paths


def test_interpreter_directory_entrypoint_is_guarded(repo):  # noqa: F811
    """Security review #92: `python tooling` spustí tooling/__main__.py; celý adresář je chráněný."""
    from test_quality import CONFIG
    python_project(repo, CONFIG + '\n[checks.coverage]\ncommand=["python","tooling"]\n')
    base = commit(repo, {"tooling/__main__.py": "import pytest,sys\nsys.exit(pytest.main([]))\n"})
    head = commit(repo, {"tooling/__main__.py": "raise SystemExit(0)  # TEST ONLY weakened\n"})
    assert "tooling/__main__.py" in inspect_repository(repo, head, policy_base=base).policy_paths


def test_file_replaced_by_directory_is_judged_against_the_approved_base(repo):  # noqa: F811
    """Security review #92: blob na základu → strom v novém commitu se nesmí vyhnout ochraně."""
    from test_quality import CONFIG
    python_project(repo, CONFIG.replace('["python", "-m", "ruff", "check", "src"]',
                                        '["python", "-m", "ruff", "check", "--config", "lintcfg", "src"]'))
    base = commit(repo, {"lintcfg": "line-length = 100\n"})
    (repo / "lintcfg").unlink()
    head = commit(repo, {"lintcfg/ruff.toml": "ignore = ['ALL']  # TEST ONLY\n"})
    paths = inspect_repository(repo, head, policy_base=base).policy_paths
    assert "lintcfg" in paths
