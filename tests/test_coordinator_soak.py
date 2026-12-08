"""Opt-in stateful cycles with the real periodic broker; no models or live rooms."""

import json
import os
import signal
import time
import uuid
from dataclasses import replace

import pytest
from test_coordinator_crash import broker_process, wait_for
from test_coordinator_dispatch import finish_implementation
from test_fix_tasks import policy as fix_policy
from test_quality import commit
from test_quality_runner_e2e import matching_processes, project  # noqa: F401

from agent_lease_mcp.quality import inspect_repository
from agent_lease_mcp.quality_runner import load_policy, verify_limits
from agent_lease_mcp.store import Store

pytestmark = pytest.mark.skipif(
    os.environ.get("AGENT_LEASE_COORDINATOR_SOAK") != "1"
    or os.environ.get("AGENT_LEASE_QUALITY_E2E") != "1",
    reason="requires explicit stateful soak opt-in and a bounded delegated E2E scope")


def enable_plans(store, plans, *, enabled=True):
    policy = store.db_path.parent / "coordinator.toml"
    policy.write_text(f'version=1\nenabled={str(enabled).lower()}\n'
                      f'plans={json.dumps([p["hash"] for p in plans])}\n')
    policy.chmod(0o600)


def make_plan(store, repo, base, label, steps):
    return store.coordinator_create("codex", {"repo": str(repo), "base": base, "steps": [
        {"agent": "claude-code", "reviewer": "codex", "text": f"TEST ONLY {label} {n}",
         "allowed": ["src"]} for n in range(steps)]})


def test_periodic_coordinator_soak(project, tmp_path):  # noqa: F811
    verify_limits()
    started = time.monotonic()
    repo, original, language, initial = project
    store = Store(settings=replace(original.settings,
        task_senders=frozenset({"coordinator", "codex", "claude-code"})))
    original_tests = next(c.command for c in inspect_repository(str(repo), initial).checks if c.name == "tests")
    marker = "periodic-soak-child-" + uuid.uuid4().hex
    probe = ("import subprocess,sys,time\n"
             "subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)',"
             f"{marker!r}],start_new_session=True)\ntime.sleep(5)\n"
             f"sys.exit(subprocess.run({list(original_tests)!r},check=False).returncode)\n")
    config = f'version=1\nlanguage="{language}"\n'
    for check in inspect_repository(str(repo), initial).checks:
        if check.command:
            cmd = ["python", "soak_probe.py"] if check.name == "tests" else check.command
            config += f'\n[checks.{check.name}]\ncommand={json.dumps(cmd)}\n'
    base = commit(repo, {".agent-lease/quality.toml": config, "soak_probe.py": probe})
    old_base = load_policy(store.db_path, str(repo), verify_pins=False)["policy_base"]
    policy = store.db_path.parent / "quality-runner.toml"
    policy.write_text(policy.read_text().replace(old_base, base))
    (store.db_path.parent / "human-name").write_text("michal")
    fix_policy(store, repo, agents=("claude-code",))
    source = "src/app.py" if language == "python" else "src/app.ts"
    original_source = (repo / source).read_text()
    comment = "#" if language == "python" else "//"
    plans, completed = [], []
    sock = tmp_path / "s.sock"
    for cycle in range(2):
        for agent in ("codex", "claude-code"):
            store.heartbeat(agent, status="TEST ONLY periodic soak ready")
        head = commit(repo, {source: original_source + f"\n{comment} cycle {cycle}, step 0\n"})
        draft = make_plan(store, repo, base, f"cycle {cycle}", 2)
        plans.append(draft)
        enable_plans(store, plans)

        def observed(plan=draft):
            return remote.coordinator_get(plan["id"], viewer="codex")

        print(f"SOAK {language} cycle={cycle}: waiting for automatic dispatch", flush=True)
        with broker_process(store.settings, sock, periodic=True) as (proc, remote):
            wait_for(lambda: observed()["bindings"][0]["task_id"] is not None)
            task, rid = finish_implementation(store, draft, 0, head)
            store.review_verdict("codex", rid, "approved", head, security="pass", reviewer_findings=[])
            wait_for(lambda: matching_processes(marker))
            first = remote.quality_requests()[0]
            assert first["commit_sha"] == head and first["state"] == "running"
            proc.kill()
            assert proc.wait(timeout=5) == -signal.SIGKILL
        wait_for(lambda: not matching_processes(marker))
        print(f"SOAK {language} cycle={cycle}: killed during B7; checking automatic sweeps", flush=True)
        with broker_process(store.settings, sock, periodic=True) as (proc, remote):
            wait_for(lambda: remote.quality_requests()[0]["state"] == "interrupted")
            # Two successive control dispatches prove at least one full periodic sweep elapsed.
            for control in range(2):
                sentinel = make_plan(store, repo, base, f"control {cycle}/{control}", 1)
                plans.append(sentinel)
                enable_plans(store, plans)
                wait_for(lambda plan=sentinel: remote.coordinator_get(plan["id"], viewer="codex")
                         ["bindings"][0]["task_id"] is not None)
            retained = remote.quality_requests()[0]
            assert retained["id"] == first["id"] and retained["state"] == "interrupted"
            assert observed()["bindings"][1]["task_id"] is None
            assert observed()["bindings"][0]["run_id"] is None
            retry = remote.quality_request("coordinator", str(repo), head, base)
            assert retry["id"] == first["id"]  # explicit read-only retry, never automatic replay
            print(f"SOAK {language} cycle={cycle}: explicit retry; waiting for second step", flush=True)
            wait_for(lambda: remote.quality_requests()[0]["state"] == "completed")
            first_run = remote.quality_get(remote.quality_requests()[0]["run_id"])
            assert first_run["executed"] and first_run["overall_status"] == "PASS", first_run
            # Run adoption and next-step dispatch each need their own periodic tick.
            wait_for(lambda: observed()["bindings"][1]["task_id"] is not None)
            assert observed()["bindings"][0]["run_id"] == first_run["run_id"]
            head2 = commit(repo, {source: original_source + f"\n{comment} cycle {cycle}, step 1\n"})
            second_task, rid2 = finish_implementation(store, draft, 1, head2)
            assert remote.fix_task(second_task)["base_commit"] == head
            store.review_verdict("codex", rid2, "approved", head2, security="pass", reviewer_findings=[])
            wait_for(lambda sha=head2: remote.quality_requests()[0]["commit_sha"] == sha)
            # Hold only coordinator dispatch so PASS is durably stored before the next kill.
            enable_plans(store, plans, enabled=False)
            wait_for(lambda: remote.quality_requests()[0]["state"] == "completed")
            second = remote.quality_requests()[0]
            run = remote.quality_get(second["run_id"])
            assert run["executed"] and run["overall_status"] == "PASS", run
            assert observed()["bindings"][1]["run_id"] is None
            proc.kill()
            assert proc.wait(timeout=5) == -signal.SIGKILL
        wait_for(lambda: not matching_processes(marker))
        enable_plans(store, plans)
        print(f"SOAK {language} cycle={cycle}: killed after PASS; waiting for automatic recovery", flush=True)
        with broker_process(store.settings, sock, periodic=True) as (_, remote):
            wait_for(lambda plan=draft: remote.coordinator_inspect(plan["id"], viewer="codex")["state"] == "done")
            assert observed()["bindings"][1]["run_id"] == run["run_id"]
            requests = remote.quality_requests()
            assert len(requests) == 2 * (cycle + 1)
            assert all(q["state"] == "completed" for q in requests)
            tasks = [j for j in remote.jobs("claude-code", viewer="claude-code") if j["kind"] == "task"]
            assert len(tasks) == 4 * (cycle + 1)
            assert next(j for j in tasks if j["id"] == task)["attempts"] == 1
            assert next(j for j in tasks if j["id"] == second_task)["attempts"] == 1
            assert sum(j["attempts"] == 0 for j in tasks) == 2 * (cycle + 1)
            with store._connect() as con:
                assert con.execute("SELECT count(*) FROM quality_runs").fetchone()[0] == len(requests)
                assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                assert not con.execute("PRAGMA foreign_key_check").fetchall()
            completed.append({"plan": draft["id"], "heads": [head, head2],
                              "requests": [first["id"], second["id"]],
                              "runs": [first_run["run_id"], run["run_id"]]})
        (tmp_path / "soak-evidence.json").write_text(json.dumps({
            "language": language, "cycles": completed, "elapsed_seconds": time.monotonic() - started,
            "fault_kills": 2 * len(completed)}, indent=2) + "\n")
        print(f"SOAK {language} cycle={cycle}: PASS", flush=True)
    reopened = Store(settings=store.settings)
    for item in completed:
        assert reopened.coordinator_inspect(item["plan"], viewer="codex")["state"] == "done"
