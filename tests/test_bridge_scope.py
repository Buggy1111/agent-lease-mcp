"""Headless běh mostu smí jen svůj úkol (2. 12. 2026: běh pro #2594 převzal #2596–#2604 a ty visely)."""

from __future__ import annotations

import importlib
import io
import json
import sys

import pytest

from agent_lease_mcp import bridge as br
from agent_lease_mcp.bridge import Bridge, RunResult, run_command
from agent_lease_mcp.store import Store


def test_run_command_passes_the_task_number_to_the_command(tmp_path):
    cmd = f"{sys.executable} -c \"import os; print(os.environ.get('AGENT_LEASE_BRIDGE_TASK', '-'))\" {{prompt}}"
    assert run_command(cmd, "x", timeout=10, extra_env=br.bridge_task_env(42)).output == "42"
    assert run_command(cmd, "x", timeout=10).output == "-"


def test_bridge_run_carries_its_task_and_the_prompt_says_only_this_task(tmp_path, monkeypatch):
    store = Store(tmp_path / "room.db")
    mid = store.send("michal", "codex", "TEST ONLY task", kind="task")
    seen = []
    monkeypatch.setattr(br, "run_command", lambda template, prompt, **kw: seen.append((prompt, kw)) or RunResult(True, "ok"))
    Bridge(store, "codex", "echo {prompt}", interactive_grace=0, after_message_id=0).step()
    prompt, kw = seen[0]
    assert kw["extra_env"] == {"AGENT_LEASE_BRIDGE_TASK": str(mid)}
    assert f"Work only on #{mid}: do not accept" in prompt


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_LEASE_DB", str(tmp_path / "room.db"))
    monkeypatch.setenv("AGENT_NAME", "codex")
    from agent_lease_mcp import server
    importlib.reload(server)
    return server


def test_mcp_accept_in_a_bridge_run_refuses_other_tasks(server, tmp_path, monkeypatch):
    store = Store(tmp_path / "room.db")
    own = store.send("claude-code", "codex", "TEST ONLY own", kind="task")
    other = store.send("claude-code", "codex", "TEST ONLY other", kind="task")
    monkeypatch.setenv("AGENT_LEASE_BRIDGE_TASK", str(own))
    refused = server.accept(other, "TEST ONLY")
    assert refused["ok"] is False and f"#{own} only" in refused["reason"]
    assert store.awaiting_accept("codex") and other in [m["id"] for m in store.awaiting_accept("codex")]
    monkeypatch.delenv("AGENT_LEASE_BRIDGE_TASK")
    assert server.accept(other, "TEST ONLY")["ok"] is True   # interaktivní relace beze změny


def test_context_hook_in_a_bridge_run_touches_nothing(tmp_path, monkeypatch, capsys):
    from agent_lease_mcp.lifecycle import context_main
    db = tmp_path / "room.db"
    monkeypatch.setenv("AGENT_LEASE_DB", str(db))
    monkeypatch.setenv("AGENT_NAME", "codex")
    store = Store(db)
    other = store.send("claude-code", "codex", "TEST ONLY other", kind="task")
    monkeypatch.setenv("AGENT_LEASE_BRIDGE_TASK", "999")
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"hook_event_name": "UserPromptSubmit"})))
    assert context_main() == 0
    out = capsys.readouterr().out
    assert "task #999 only" in out and "WAITING FOR YOUR ACKNOWLEDGEMENT" not in out and "TEST ONLY" not in out
    assert store.cursor("codex") == 0                                  # vzkazy zůstaly interaktivní relaci
    assert [m["id"] for m in store.undelivered("codex")] == [other]


def test_stdio_child_without_the_variable_finds_it_in_its_ancestor(tmp_path):
    """Jako MCP server pod Codexem: Codex mu proměnnou nepředá, předek (codex exec) ji má (review #76)."""
    import subprocess
    grandchild = "from agent_lease_mcp.bridge_scope import bridge_task; print(bridge_task() or '-')"
    child = ("import subprocess, sys, os; "
             f"r = subprocess.run([sys.executable, '-c', {grandchild!r}], env={{'PYTHONPATH': os.environ['PYTHONPATH']}}, "
             "capture_output=True, text=True); print(r.stdout.strip())")
    env = {"PYTHONPATH": str(__import__("agent_lease_mcp").__path__[0].rsplit("/", 1)[0]), "PATH": "/usr/bin:/bin"}
    out = subprocess.run([sys.executable, "-c", child], check=False, env={**env, "AGENT_LEASE_BRIDGE_TASK": "2594"},
                         capture_output=True, text=True, timeout=30)
    assert out.stdout.strip() == "2594"
    out = subprocess.run([sys.executable, "-c", child], check=False, env=env, capture_output=True, text=True, timeout=30)
    assert out.stdout.strip() == "-"   # interaktivní relace bez předka s proměnnou


def test_next_task_in_a_bridge_run_takes_nothing(server, tmp_path, monkeypatch):
    store = Store(tmp_path / "room.db")
    other = store.send("claude-code", "codex", "TEST ONLY other", kind="task")
    monkeypatch.setenv("AGENT_LEASE_BRIDGE_TASK", "1")
    assert server.next_task()["task"] is None
    assert [m["id"] for m in store.awaiting_accept("codex")] == [other]   # pořád čeká na interaktivní relaci


def test_fix_sandbox_keeps_the_task_marker(tmp_path):
    from agent_lease_mcp import fix_runner
    args = fix_runner.sandbox_argv(tmp_path, ["true"], home=tmp_path, env={"AGENT_LEASE_BRIDGE_TASK": "7"})
    i = args.index("AGENT_LEASE_BRIDGE_TASK")
    assert args[i - 1] == "--setenv" and args[i + 1] == "7"
