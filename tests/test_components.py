"""Money helpers: jackpot amounts must read with thousands separators."""

from __future__ import annotations

import pytest
from streamlit.testing.v1 import AppTest

from ui.components import money, parse_money


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("20,000,000", 20_000_000.0),
        ("$20,000,000", 20_000_000.0),
        (" 20 000 000 ", 20_000_000.0),
        ("20，000，000", 20_000_000.0),  # full-width commas
        ("1,250,000.50", 1_250_000.5),
        ("", None),
        ("   ", None),
        ("not a number", None),
        ("nan", None),
        ("inf", None),
    ],
)
def test_parse_money(text, expected):
    assert parse_money(text) == expected


def test_money_uses_commas():
    assert money(20_000_000) == "$20,000,000"
    assert money(1_250_000.5, 2) == "$1,250,000.50"


def test_money_input_displays_and_accepts_commas(temp_db):
    app = AppTest.from_string(
        "import streamlit as st\n"
        "from ui.components import money_input\n"
        "value = money_input('Jackpot', 20_000_000, min_value=1_000_000, key='jackpot')\n"
        "st.write(f'value={value}')\n",
        default_timeout=60,
    )
    app.run()
    assert not app.exception
    field = app.text_input(key="jackpot")
    assert field.value == "20,000,000"

    field.set_value("1,250,000").run()
    assert not app.exception
    assert app.text_input(key="jackpot").value == "1,250,000"
    assert any("value=1250000.0" in str(m.value) for m in app.markdown)

    # Typing an ungrouped amount re-groups it once the field is committed.
    app.text_input(key="jackpot").set_value("15000000").run()
    assert not app.exception
    assert app.text_input(key="jackpot").value == "15,000,000"
    assert any("value=15000000.0" in str(m.value) for m in app.markdown)
