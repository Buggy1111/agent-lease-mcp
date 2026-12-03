"""Deterministic supplements to the mixed chaos run; synthetic data and processes only."""

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from test_coordinator_dispatch import (
    complete_quality,
    finish_implementation,
    fixture,  # noqa: F401
)
from test_quality import commit

from agent_lease_mcp.bridge import Bridge
from agent_lease_mcp.config import Settings
from agent_lease_mcp.store import Store


def _headless_case(root, scenario):
    root = Path(root)
    store = Store(settings=Settings(root / "room.db", "acceptance-agent", 1800))
    target, foreign, marker = root / "own.py", root / "interactive.py", root / "effect"
    injected = root / "fifo-injected"
    store.edit_gate(str(foreign), "acceptance-agent", session="TEST-ONLY-interactive")
    mid = store.send("michal", "acceptance-agent", "TEST ONLY bounded acceptance", kind="task")
    script = root / "worker.py"
    if scenario == "fifo":
        script.write_text("import os,time\nfrom agent_lease_mcp.bridge_scope import CHECKPOINT_ENV\n"
                          "os.mkfifo(os.environ[CHECKPOINT_ENV])\n"
                          f"from pathlib import Path\nPath({str(injected)!r}).touch()\ntime.sleep(3)\n"
                          f"from pathlib import Path\nPath({str(marker)!r}).touch()\n")
    else:
        script.write_text("import os\nfrom pathlib import Path\nfrom agent_lease_mcp.store import Store\n"
                          f"s=Store(Path({str(store.db_path)!r}))\n"
                          "mid=os.environ['AGENT_LEASE_BRIDGE_TASK']\n"
                          f"assert s.edit_gate({str(target)!r},'acceptance-agent',session='bridge-run-'+mid) is None\n"
                          f"Path({str(marker)!r}).touch()\nprint('TEST ONLY child finished')\n")
    bridge = Bridge(store, "acceptance-agent", shlex.join([sys.executable, str(script)]),
                    timeout=.8 if scenario == "fifo" else 3, interactive_grace=0, after_message_id=0)
    bridge.step()
    state = next(j["state"] for j in store.jobs("acceptance-agent") if j["id"] == mid)
    if scenario == "fifo":
        assert injected.exists() and state == "needs_review", state
        assert not marker.exists()  # supervision timed out the real child despite its FIFO
    else:
        assert marker.exists() and state == "succeeded", state
        assert store.holder_of(str(target)) is None
    assert store.holder_of(str(foreign)) is not None


@pytest.mark.parametrize("scenario", ["fifo", "lease_cleanup"])
def test_headless_acceptance_uses_a_real_bounded_child(tmp_path, scenario):
    source = Path(__file__).resolve().parents[1] / "src"
    # V sandboxu B7 leží pytest a knihovny na PYTHONPATH (/tools/site) a stdlib na PYTHONHOME: zachovat je.
    inherited = [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]
    env = {"PATH": os.defpath, "LANG": "C.UTF-8",
           "PYTHONPATH": os.pathsep.join((str(source), str(Path(__file__).parent), *inherited)),
           **{k: os.environ[k] for k in ("PYTHONHOME",) if k in os.environ}}
    result = subprocess.run([sys.executable, "-c",
        "import sys; from test_acceptance_scenarios import _headless_case; _headless_case(*sys.argv[1:])",
        str(tmp_path), scenario], env=env, capture_output=True, text=True, timeout=15, check=False)
    assert result.returncode == 0, result.stderr


def test_a_retained_b7_pass_for_another_sha_cannot_complete_the_plan(request):
    store, draft, first_head, _ = request.getfixturevalue("fixture")
    store._coordinator_sweep()
    first_task, first_review = finish_implementation(store, draft, 0, first_head)
    store.review_verdict("codex", first_review, "approved", first_head, security="pass", reviewer_findings=[])
    store._coordinator_sweep()
    complete_quality(store, draft, first_head, first_task)  # synthetic private collector, not runner E2E
    store._coordinator_sweep()
    store._coordinator_sweep()
    first_run = store.coordinator_inspect(draft["id"], viewer="codex")["bindings"][0]["run_id"]
    second_head = commit(Path(draft["plan"]["repo"]), {"src/app.py": "answer = 43\n"})
    second_task, second_review = finish_implementation(store, draft, 1, second_head)
    store.review_verdict("codex", second_review, "approved", second_head, security="pass", reviewer_findings=[])
    assert store.quality_get(first_run)["overall_status"] == "PASS"
    assert first_head != second_head
    store.coordinator_bind("codex", draft["id"], 1, second_task, second_head, second_review, first_run)
    for current in (store, Store(settings=store.settings)):
        result = current.coordinator_inspect(draft["id"], viewer="codex")
        assert result["steps"][0]["state"] == "done"
        assert result["steps"][1]["state"] == "needs_review"
        assert result["state"] != "done"
