"""Offline parsing helpers used by the collectors."""

from __future__ import annotations

from datetime import date

import pytest

from collectors.official_results import _money, parse_long_date, validate_draw


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Draw 1593 - Thursday 26 November 2026", date(2026, 11, 26)),
        ("Thursday 19 November", date(2025, 11, 19)),
        ("Thu, 3 September 2026", date(2026, 9, 3)),
        ("no date here", None),
    ],
)
def test_parse_long_date(text, expected):
    if expected is None:
        assert parse_long_date(text, default_year=2025) is None
    elif "November" in text and "2025" not in text and "2026" not in text:
        assert parse_long_date(text, default_year=2025) == expected
    else:
        assert parse_long_date(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("$100,000,000.00", 100_000_000.0),
        ("$360,612.25", 360_612.25),
        ("$0.00 Jackpotted to Draw 1594", 0.0),
        ("AU$150 Million", 150.0),
        ("no money", None),
    ],
)
def test_money_parses_only_the_first_figure(text, expected):
    """A cell such as '$0.00 Jackpotted to Draw 1594' must not become 0.001594."""
    assert _money(text) == expected


def test_validate_draw_rejects_bad_data():
    assert validate_draw([1, 2, 3, 4, 5, 6, 7], 1) == []
    assert validate_draw([1, 2, 3, 4, 5, 6], 1) != []
    assert validate_draw([1, 1, 2, 3, 4, 5, 6], 1) != []
    assert validate_draw([1, 2, 3, 4, 5, 6, 36], 1) != []
    assert validate_draw([1, 2, 3, 4, 5, 6, 7], 21) != []


def test_zero_padded_dividend_url():
    """National-Lottery only resolves zero-padded dates."""
    from collectors.official_results import NLC_DIVIDENDS

    url = NLC_DIVIDENDS.format(d=5, m=11, y=2026)
    assert url.endswith("/05-11-2026")
