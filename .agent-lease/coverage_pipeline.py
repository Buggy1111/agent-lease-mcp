"""Quality Gate (B7): celá sada pytest jednou pod coverage.py → výsledek testů i coverage.json pro CRAP.

Spouští ho runner v sandboxu jako příkaz pro `tests` i `coverage` (stejný příkaz = jeden běh).
Leží v .agent-lease/, takže každá jeho změna je chráněná cesta politiky (review #92).
Kód v podprocesech coverage neměří (viz docs/research/2026-12-03-crap-calibration-ada.md).
"""

import sys

import coverage
import pytest

cov = coverage.Coverage(source=["src"])
cov.start()
code = pytest.main(["-q", "-p", "no:cacheprovider"])
cov.stop()
cov.json_report(outfile="coverage.json")
sys.exit(int(code))
