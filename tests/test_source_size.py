"""Michal's source-file limit applies to every file, including web assets."""

from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "src"


@pytest.mark.parametrize(
    "path",
    sorted(path for path in SOURCE.rglob("*") if path.is_file() and "__pycache__" not in path.parts),
    ids=lambda path: str(path.relative_to(SOURCE)),
)
def test_source_file_has_at_most_800_lines(path):
    lines = len(path.read_bytes().splitlines())
    assert lines <= 800, f"{path.relative_to(SOURCE)} has {lines} lines (maximum 800)"
