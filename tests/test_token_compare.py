"""Lease tokeny se porovnávají v konstantním čase (Ada 9. 12. 2026, nález z ruční bezpečnostní kontroly)."""

import pytest

from agent_lease_mcp._store_common import _same_token


@pytest.mark.parametrize("given,stored,ok", [
    ("a" * 32, "a" * 32, True), ("a" * 32, "b" * 32, False), ("a" * 32, "a" * 31, False),
    (None, None, False), ("", "", False), (None, "a" * 32, False), ("a" * 32, None, False)])
def test_same_token_never_matches_missing_tokens(given, stored, ok):
    assert _same_token(given, stored) is ok
