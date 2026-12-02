"""Report zastaralé paměti: jen čtení, jen cesty pod vlastním domovem (TEST ONLY data)."""

from __future__ import annotations

from agent_lease_mcp.memory_stale import MAX_PATHS, missing_paths, stale_report
from agent_lease_mcp.web_data import memory_report


def test_missing_paths_only_under_own_home(tmp_path):
    home = tmp_path / "home" / "tester"
    (home / "dev" / "kept").mkdir(parents=True)
    text = (f"Projekt v ~/dev/kept a ~/dev/gone, také {home}/dev/old-repo. "
            "Cizí stroj /home/bot/dev/x, mimo domov /etc/nothing-here, zkratka ~/.nvm/.../bin/x, "
            "opakování ~/dev/gone.")
    assert missing_paths(text, home) == ["~/dev/gone", f"{home}/dev/old-repo"]
    assert missing_paths("", home) == []
    many = " ".join(f"~/gone{i}" for i in range(MAX_PATHS + 5))
    assert len(missing_paths(many, home)) == MAX_PATHS


def test_report_covers_agent_notes_and_knowledge(tmp_path):
    home = tmp_path / "home" / "tester"
    memory = tmp_path / "home" / "tester" / ".claude" / "projects" / "-p" / "memory"
    memory.mkdir(parents=True)
    (memory / "old.md").write_text("---\nname: old-note\ntype: project\n---\nTEST ONLY: repo ~/dev/moved-away\n")
    (memory / "fresh.md").write_text("---\nname: fresh\n---\nTEST ONLY: žádná cesta\n")
    report = memory_report(home)
    old = next(n for n in report["ada"] if n["name"] == "old-note")
    assert old["missing"] == ["~/dev/moved-away"]
    assert next(n for n in report["ada"] if n["name"] == "fresh")["missing"] == []
    knowledge = [{"id": 5, "symptom": "TEST ONLY build", "solution": "spusť ~/dev/gone/build.sh"},
                 {"id": 6, "symptom": "TEST ONLY ok", "cause": "bez cest"}]
    rows = stale_report(report, knowledge, home)
    assert rows == [{"source": "ada", "id": old["id"], "title": "old-note", "missing": ["~/dev/moved-away"]},
                    {"source": "knowledge", "id": "#5", "title": "TEST ONLY build", "missing": ["~/dev/gone/build.sh"]}]


def test_knowledge_entries_for_the_web_get_missing_paths(tmp_path):
    from agent_lease_mcp.memory_stale import with_missing
    home = tmp_path / "home" / "tester"
    (home / "dev" / "kept").mkdir(parents=True)
    out = with_missing([{"id": 1, "symptom": "TEST ONLY", "solution": "~/dev/kept a ~/dev/gone"}], home)
    assert out == [{"id": 1, "symptom": "TEST ONLY", "solution": "~/dev/kept a ~/dev/gone", "missing": ["~/dev/gone"]}]


def test_paths_cannot_escape_home_via_dotdot_or_symlink(tmp_path):
    """Review #80: ani ../, ani symlink pod domovem nesmí prozradit existenci souboru mimo domov."""
    home = tmp_path / "home" / "tester"
    home.mkdir(parents=True)
    outside = tmp_path / "outside"
    (outside / "exists").mkdir(parents=True)
    (home / "link").symlink_to(outside)
    text = "~/../../outside/exists ~/../../outside/gone ~/link/exists ~/link/gone"
    assert missing_paths(text, home) == []


def test_overlong_name_is_skipped_not_raised(tmp_path):
    home = tmp_path / "home" / "tester"
    home.mkdir(parents=True)
    assert missing_paths("~/" + "x" * 300 + " ~/dev/gone", home) == ["~/dev/gone"]
