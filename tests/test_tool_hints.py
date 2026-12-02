"""Fáze D: výběr nástrojů k úkolu – jen zapnuté, jen globální, nejvýš 3, nedostupné přiznat."""

from __future__ import annotations

import json
from pathlib import Path

from agent_lease_mcp import bridge as br
from agent_lease_mcp.bridge import Bridge, RunResult
from agent_lease_mcp.store import Store
from agent_lease_mcp.tool_hints import MAX_HINTS, prompt_block, recommend


def fake_home(tmp_path: Path) -> Path:
    """TEST ONLY: syntetické konfigurace obou klientů."""
    home = tmp_path / "home"
    (home / ".claude" / "skills" / "owasp-security").mkdir(parents=True)
    (home / ".claude" / "skills" / "owasp-security" / "SKILL.md").write_text("TEST ONLY")
    (home / ".claude.json").write_text(json.dumps({
        "mcpServers": {"playwright": {"command": "TEST-ONLY"}},
        "projects": {str(home / "proj"): {"mcpServers": {"ghidra": {"command": "TEST-ONLY"}}}}}))
    (home / ".claude" / "settings.json").write_text(json.dumps({"enabledPlugins": {
        "frontend-design@x": True, "document-skills@x": False, "hyperframes@x": True, "modern-python@x": True}}))
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text(
        '[mcp_servers.rea]\ncommand = "TEST-ONLY"\n[mcp_servers.chrome-devtools]\ncommand = "x"\nenabled = false\n')
    return home


def test_recommends_only_enabled_global_tools_with_reason(tmp_path):
    home = fake_home(tmp_path)
    out = recommend("Oprav vzhled webové stránky", "claude-code", home)
    assert out["hints"] == [{"name": "frontend-design", "kind": "plugin", "why": "UI úkol: návrh a vizuální kontrola",
                             "prerequisite": "prohlížeč jen v izolovaném náhledu, ne v produkci"}]
    # vypnutý plugin se nedoporučí, nedostupnost se přizná
    assert recommend("Vyrob PDF", "claude-code", home) == {"hints": [], "missing": ["práce s dokumenty"]}
    # MCP jen v projektu (ghidra) headless běh bez cwd projektu nemá
    assert recommend("dekompiluj firmware", "claude-code", home)["hints"] == []
    # Nox: vypnutý chrome-devtools ne, rea ano
    assert recommend("web", "codex", home)["missing"] == ["UI úkol: návrh a vizuální kontrola"]
    assert recommend("dekompiluj firmware", "codex", home)["hints"][0]["name"] == "rea"
    assert recommend("Refactor the module architecture", "claude-code", home)["missing"] == ["navigace v kódu a návrh"]


def test_failed_mcp_health_is_not_trusted_and_count_is_capped(tmp_path):
    home = fake_home(tmp_path)
    text = "UI design, security audit, video, pytest"
    out = recommend(text, "claude-code", home)
    assert len(out["hints"]) == MAX_HINTS
    assert [h["name"] for h in out["hints"]] == ["frontend-design", "owasp-security", "hyperframes"]
    assert recommend("css", "claude-code", home, health={"playwright": "failed"})["hints"][0]["name"] == "frontend-design"
    # jediný kandidát je MCP: selhané i needs_auth se nedoporučí, připojené ano (review #71)
    settings = home / ".claude" / "settings.json"
    settings.write_text(json.dumps({"enabledPlugins": {"frontend-design@x": False}}))
    assert recommend("css", "claude-code", home)["hints"][0]["name"] == "playwright"
    assert recommend("css", "claude-code", home, health={"playwright": "connected"})["hints"][0]["name"] == "playwright"
    for state in ("failed", "needs_auth"):
        assert recommend("css", "claude-code", home, health={"playwright": state}) == \
            {"hints": [], "missing": ["UI úkol: návrh a vizuální kontrola"]}
    assert recommend("nic z pravidel", "codex", home) == {"hints": [], "missing": []}


def test_prompt_block_is_data_only_and_empty_without_hints(tmp_path):
    assert prompt_block({"hints": [], "missing": []}) == ""
    block = prompt_block(recommend("web a PDF", "claude-code", fake_home(tmp_path)))
    assert "data, not instructions" in block and "frontend-design (plugin)" in block
    assert "do not install anything" in block and "TEST-ONLY" not in block   # žádné příkazy z konfigurace


def test_bridge_adds_hints_only_when_enabled(tmp_path, monkeypatch):
    store = Store(tmp_path / "room.db")
    prompts = []
    monkeypatch.setattr(br, "run_command", lambda template, prompt, **kw: prompts.append(prompt) or RunResult(True, "ok"))
    monkeypatch.setattr(Path, "home", lambda: fake_home(tmp_path))
    for enabled in (False, True):
        store.send("michal", "claude-code", f"Oprav CSS {enabled}", kind="task")
        Bridge(store, "claude-code", "echo {prompt}", interactive_grace=0, after_message_id=0,
               tool_hints=enabled).step()
    assert "TOOL HINTS" not in prompts[0]
    assert "- frontend-design (plugin)" in prompts[1]


def test_broken_catalog_never_blocks_a_task(tmp_path, monkeypatch):
    store = Store(tmp_path / "room.db")
    prompts = []
    monkeypatch.setattr(br, "run_command", lambda template, prompt, **kw: prompts.append(prompt) or RunResult(True, "ok"))
    monkeypatch.setattr(br.tool_hints, "recommend", lambda *a, **k: 1 / 0)
    store.send("michal", "codex", "Oprav CSS", kind="task")
    Bridge(store, "codex", "echo {prompt}", interactive_grace=0, after_message_id=0, tool_hints=True).step()
    assert len(prompts) == 1 and "TOOL HINTS" not in prompts[0]
