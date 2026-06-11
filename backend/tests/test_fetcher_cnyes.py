# backend/tests/test_fetcher_cnyes.py
from datetime import date
from pathlib import Path
import pytest

FIXTURE = Path(__file__).parent / "fixtures" / "cnyes_ratediff.html"


def _load_fixture_html():
    return FIXTURE.read_text(encoding="utf-8")


def test_parse_ratediff_returns_list_of_dicts():
    from backend.data.fetcher_cnyes import parse_ratediff_html
    rows = parse_ratediff_html(_load_fixture_html())
    assert isinstance(rows, list)
    assert len(rows) >= 10
    assert all(isinstance(r, dict) for r in rows)


def test_parse_ratediff_has_expected_keys():
    from backend.data.fetcher_cnyes import parse_ratediff_html
    rows = parse_ratediff_html(_load_fixture_html())
    sample = rows[0]
    for k in ("rating_date", "symbol", "analyst_source",
              "action", "old_rating", "new_rating",
              "old_target", "new_target"):
        assert k in sample, f"missing key {k}"


def test_parse_ratediff_date_normalized():
    from backend.data.fetcher_cnyes import parse_ratediff_html
    rows = parse_ratediff_html(_load_fixture_html())
    for r in rows:
        assert isinstance(r["rating_date"], date)


def test_parse_ratediff_symbol_split_from_codename():
    """6274-台燿 → symbol='6274'."""
    from backend.data.fetcher_cnyes import parse_ratediff_html
    rows = parse_ratediff_html(_load_fixture_html())
    for r in rows:
        assert r["symbol"].isdigit() or r["symbol"].isalnum()
        assert "-" not in r["symbol"]
        assert 4 <= len(r["symbol"]) <= 6


def test_parse_ratediff_analyst_source_default_factset():
    from backend.data.fetcher_cnyes import parse_ratediff_html
    rows = parse_ratediff_html(_load_fixture_html())
    assert all(r["analyst_source"] == "Factset" for r in rows)


def test_parse_ratediff_targets_are_float_or_none():
    from backend.data.fetcher_cnyes import parse_ratediff_html
    rows = parse_ratediff_html(_load_fixture_html())
    for r in rows:
        assert r["old_target"] is None or isinstance(r["old_target"], float)
        assert r["new_target"] is None or isinstance(r["new_target"], float)


def test_parse_ratediff_comma_in_number():
    """新目標價如 '1,745' 應 parse 成 1745.0。"""
    from backend.data.fetcher_cnyes import _parse_target
    assert _parse_target("1,745") == 1745.0
    assert _parse_target("1,234,567") == 1234567.0
    assert _parse_target("123.5") == 123.5


def test_parse_target_empty_returns_none():
    from backend.data.fetcher_cnyes import _parse_target
    assert _parse_target("") is None
    assert _parse_target("-") is None
    assert _parse_target("—") is None
    assert _parse_target(None) is None


def test_parse_ratediff_empty_html_returns_empty_list():
    from backend.data.fetcher_cnyes import parse_ratediff_html
    assert parse_ratediff_html("") == []
    assert parse_ratediff_html("<html><body>no table</body></html>") == []


def test_parse_ratediff_malformed_html_no_exception():
    from backend.data.fetcher_cnyes import parse_ratediff_html
    rows = parse_ratediff_html("<table><tr><td>broken")
    assert isinstance(rows, list)
