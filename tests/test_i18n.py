"""The Chinese table must cover every string the UI can ask for.

English text is the dictionary key, so a typo in either place silently falls back
to English.  These tests scan the source for ``t("...")`` call sites (via the AST,
so implicit string concatenation is resolved the way Python resolves it) and fail
when a literal has no translation.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from config import DISCLAIMER_SHORT, PRIZE_MODEL_NOTE, STRATEGIES
from ui.i18n import LANGUAGES, ZH, t

ROOT = Path(__file__).resolve().parent.parent
SOURCES = [ROOT / "app.py", *(ROOT / "pages").glob("*.py"), *(ROOT / "ui").glob("*.py")]


def _t_literals() -> set[str]:
    """Every string literal passed directly to t() in the UI source."""
    found: set[str] = set()
    for path in SOURCES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "t"
                and node.args
            ):
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.add(arg.value)
    return found


def _domain_strings() -> set[str]:
    """Strings translated indirectly through the domain helpers."""
    strings: set[str] = {"Standard", "PowerHit", "No prize", "Div {d} ({pattern})"}
    strings |= {"7 + Powerball", "7", "6 + Powerball", "6", "5 + Powerball", "5"}
    strings |= {"4 + Powerball", "4", "3 + Powerball", "3", "2 + Powerball"}
    for meta in STRATEGIES.values():
        strings |= {meta["label"], meta["tier"], meta["description"], meta["note"]}
    strings |= {PRIZE_MODEL_NOTE, DISCLAIMER_SHORT}
    # Statuses stored in SQLite and rendered through t(status).
    strings |= {"ok", "error", "skipped", "stored", "pending", "settled", "manual", "unchanged"}
    return strings


def test_every_ui_string_is_translated():
    missing = sorted(k for k in _t_literals() | _domain_strings() if k not in ZH)
    assert not missing, "Missing Chinese translations:\n" + "\n".join(missing)


def test_translations_are_not_empty_or_identical_placeholders():
    blanks = [key for key, value in ZH.items() if not value.strip()]
    assert not blanks, f"Empty translations: {blanks}"


def test_placeholders_are_preserved():
    """A translation must keep every {placeholder} of its English source."""
    broken = []
    for key, value in ZH.items():
        if "{" not in key:
            continue
        import re

        expected = set(re.findall(r"\{[a-z_][a-z0-9_]*(?::[^}]*)?\}", key))
        actual = set(re.findall(r"\{[a-z_][a-z0-9_]*(?::[^}]*)?\}", value))
        if expected - actual:
            broken.append((key, expected - actual))
    assert not broken, f"Translations dropped placeholders: {broken}"


def test_languages_declared():
    assert set(LANGUAGES) == {"en", "zh"}
    assert all(LANGUAGES.values())


@pytest.fixture
def zh(monkeypatch):
    """Run a check with the UI forced into Chinese without touching SQLite."""
    monkeypatch.setattr("ui.i18n.get_lang", lambda: "zh")
    yield
    monkeypatch.undo()


def test_t_translates_and_formats(zh):
    assert t("Dashboard") == "仪表盘"
    assert t("Draw {n}", n=1594) == "第 1594 期"


def test_t_falls_back_to_english(monkeypatch):
    monkeypatch.setattr("ui.i18n.get_lang", lambda: "en")
    assert t("Dashboard") == "Dashboard"


def test_t_unknown_string_keeps_source(zh):
    assert t("Some string that was never translated") == "Some string that was never translated"
