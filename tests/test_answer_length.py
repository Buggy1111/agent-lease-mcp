"""Dlouhá odpověď agenta se zkracuje od konce, ne od začátku (2. 12. 2026: ztracená půlka posudku #2640)."""

from __future__ import annotations

import sys

from agent_lease_mcp import _bridge_commands as br
from agent_lease_mcp.bridge import run_command


def test_clip_answer_keeps_the_beginning_and_says_so():
    assert br.clip_answer("TEST ONLY") == "TEST ONLY"
    text = "ZAČÁTEK " + "x" * 20_000 + " KONEC"
    out = br.clip_answer(text)
    assert out.startswith("ZAČÁTEK ") and "KONEC" not in out
    assert out.endswith(f"[… zkráceno: odpověď měla {len(text)} znaků, zobrazeno prvních {br.ANSWER_CHARS}]")
    assert len(out) < 20_000   # vejde se do MAX_TEXT_CHARS i s hlavičkou výsledku


def test_codex_last_message_keeps_a_long_answer_whole(tmp_path):
    answer = "Sekce Ponytail\n" + "a" * 6000 + "\nSekce Graphify"
    script = tmp_path / "fake_codex.py"
    script.write_text(f"import sys\nopen(sys.argv[1], 'w').write({answer!r})\nprint('{{\"usage\": null}}')\n")
    out = run_command(f"{sys.executable} {script} {{last_message}} --json {{prompt}}", "x", timeout=10)
    assert out.ok and out.output == answer


def test_claude_json_answer_is_kept_from_the_start(tmp_path):
    answer = "Sekce Ponytail " + "b" * 6000 + " Sekce Graphify"
    script = tmp_path / "fake_claude.py"
    script.write_text("import json\nprint(json.dumps(" + repr({"result": answer, "usage": {"input_tokens": 1}}) + "))\n")
    out = run_command(f"{sys.executable} {script} {{prompt}} --output-format json", "x", timeout=10)
    assert out.ok and out.output == answer and out.usage["input_tokens"] == 1


def test_failure_output_still_keeps_the_end(tmp_path):
    script = tmp_path / "fail.py"
    script.write_text("import sys\nprint('S' * 6000 + ' POSLEDNÍ CHYBA')\nsys.exit(3)\n")
    out = run_command(f"{sys.executable} {script} {{prompt}}", "x", timeout=10)
    assert not out.ok and out.output.endswith("POSLEDNÍ CHYBA") and len(out.output) == 4000
