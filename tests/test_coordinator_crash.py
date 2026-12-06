"""Real broker SIGKILL and B7 recovery; disposable rooms and synthetic review roles only."""

import json
import os
import signal
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest
from test_coordinator_dispatch import finish_implementation
from test_fix_tasks import policy as fix_policy
from test_quality import commit
from test_quality_runner_e2e import matching_processes, project  # noqa: F401

from agent_lease_mcp.broker import RemoteStore, ping
from agent_lease_mcp.quality import inspect_repository
from agent_lease_mcp.quality_runner import load_policy, verify_limits
from agent_lease_mcp.store import Store

pytestmark = pytest.mark.skipif(os.environ.get("AGENT_LEASE_QUALITY_E2E") != "1",
                               reason="requires explicitly enabled bounded delegated E2E scope")


def wait_for(predicate):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.05)
    assert predicate(), "disposable broker did not reach the expected checkpoint"


@contextmanager
def broker_process(settings, sock, *, periodic=False):
    env = {"PATH": os.defpath, "LANG": "C.UTF-8", "AGENT_NAME": "codex",
           "AGENT_LEASE_DB": str(settings.db_path), "AGENT_LEASE_HUMAN": "michal",
           "AGENT_LEASE_TASK_SENDERS": ",".join(sorted(settings.task_senders)),
           "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
           **{k: os.environ[k] for k in ("PYTHONHOME",) if k in os.environ}}
    code = ("import sys; from pathlib import Path; from agent_lease_mcp.broker import serve; "
            "from agent_lease_mcp.config import Settings; "
            "serve(Settings.from_env(),Path(sys.argv[1])).serve_forever()")
    argv = ([sys.executable, "-m", "agent_lease_mcp.broker", "--socket", str(sock)] if periodic
            else [sys.executable, "-c", code, str(sock)])
    with sock.with_suffix(".log").open("ab") as output:
        proc = subprocess.Popen(argv, env=env,
                                stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT)
        try:
            wait_for(lambda: proc.poll() is not None or ping(sock, timeout=.2))
            assert proc.poll() is None, sock.with_suffix(".log").read_text()
            yield proc, RemoteStore(settings, sock, connect_retry=1)
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=5)


@pytest.mark.parametrize("phase", ["running", "completed"])
def test_coordinator_sigkill(project, tmp_path, phase):  # noqa: F811
    verify_limits()
    repo, original, language, head = project
    store = Store(settings=replace(original.settings,
        task_senders=frozenset({"coordinator", "codex", "claude-code"})))
    base = load_policy(store.db_path, str(repo), verify_pins=False)["policy_base"]
    marker = "coordinator-crash-child-" + uuid.uuid4().hex
    if phase == "running":
        inspection = inspect_repository(str(repo), head)
        config = f'version=1\nlanguage="{language}"\n'
        for check in inspection.checks:
            if check.command:
                command = ["python", "crash_probe.py"] if check.name == "tests" else check.command
                config += f'\n[checks.{check.name}]\ncommand={json.dumps(command)}\n'
        head = commit(repo, {".agent-lease/quality.toml": config,
            "crash_probe.py": "import subprocess,sys,time\n"
                "subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)',"
                f"{marker!r}],start_new_session=True)\ntime.sleep(60)\n"})
        # Pin the probe in the synthetic baseline; only the implementation change is reviewed.
        source = "src/app.py" if language == "python" else "src/app.ts"
        base = head
        head = commit(repo, {source: (repo / source).read_text() + "\n"})
        policy = store.db_path.parent / "quality-runner.toml"
        old_base = load_policy(store.db_path, str(repo), verify_pins=False)["policy_base"]
        policy.write_text(policy.read_text().replace(old_base, base))
    (store.db_path.parent / "human-name").write_text("michal")
    fix_policy(store, repo, agents=("claude-code",))
    for agent in ("codex", "claude-code"):
        store.heartbeat(agent, status="TEST ONLY crash pilot ready")
    draft = store.coordinator_create("codex", {"repo": str(repo), "base": base, "steps": [
        {"agent": "claude-code", "reviewer": "codex", "text": f"TEST ONLY crash step {n}",
         "allowed": ["src"]} for n in range(2)]})
    policy = store.db_path.parent / "coordinator.toml"
    policy.write_text(f'version=1\nenabled=true\nplans=["{draft["hash"]}"]\n')
    policy.chmod(0o600)
    store._coordinator_sweep()
    _, rid = finish_implementation(store, draft, 0, head)
    store.review_verdict("codex", rid, "approved", head, security="pass", reviewer_findings=[])
    store._coordinator_sweep()
    request = store.quality_requests()[0]
    assert request["state"] == "queued"
    sock = tmp_path / "b.sock"
    with broker_process(store.settings, sock) as (proc, remote):
        if phase == "running":
            wait_for(lambda: matching_processes(marker))
            assert remote.quality_requests()[0]["state"] == "running"
        else:
            wait_for(lambda: remote.quality_requests()[0]["state"] == "completed")
            run = remote.quality_get(remote.quality_requests()[0]["run_id"])
            assert run["executed"] and run["overall_status"] == "PASS", run
        # The real quality worker runs in this child; sweeps are deliberately driven by the test.
        assert store.coordinator_get(draft["id"], viewer="codex")["bindings"][0]["run_id"] is None
        proc.kill()
        assert proc.wait(timeout=5) == -signal.SIGKILL
    wait_for(lambda: not matching_processes(marker))
    with broker_process(store.settings, sock) as (_, remote):
        expected = "interrupted" if phase == "running" else "completed"
        wait_for(lambda: remote.quality_requests()[0]["state"] == expected)
        restarted = Store(settings=store.settings)
        for _ in range(3):
            restarted._coordinator_sweep()
        state = remote.coordinator_inspect(draft["id"], viewer="codex")
        requests = remote.quality_requests()
        assert len(requests) == 1 and requests[0]["id"] == request["id"]
        assert requests[0]["state"] == expected
        with restarted._connect() as con:
            expected_runs = 1 if phase == "completed" else 0
            assert con.execute("SELECT count(*) FROM quality_runs").fetchone()[0] == expected_runs
            assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert not con.execute("PRAGMA foreign_key_check").fetchall()
        tasks = [j for j in remote.jobs("claude-code", viewer="claude-code") if j["kind"] == "task"]
        if phase == "running":
            assert len(tasks) == 1 and tasks[0]["attempts"] == 1
            assert state["state"] != "done" and state["bindings"][1]["task_id"] is None
            assert state["bindings"][0]["run_id"] is None
        else:
            assert len(tasks) == 2
            assert state["steps"][0]["state"] == "done"
            assert state["bindings"][0]["run_id"] == run["run_id"]
            second = state["bindings"][1]["task_id"]
            assert remote.fix_task(second)["base_commit"] == head
            assert next(j for j in tasks if j["id"] == second)["attempts"] == 0
            assert remote.lease_next("claude-code") is None  # restart grants no write approval
