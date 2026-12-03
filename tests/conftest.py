"""Shared test fixtures. Every test runs against a temporary SQLite file."""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import db as db_module  # noqa: E402


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    path = tmp_path / "powerball_test.db"
    monkeypatch.setattr(db_module, "DB_PATH", path)
    db_module.init_db()
    return path


@pytest.fixture()
def sample_draws():
    """Ten synthetic draws with valid, distinct number sets."""
    draws = []
    for i in range(10):
        mains = sorted(((i * 3 + j * 4) % 35) + 1 for j in range(7))
        # Guarantee seven distinct values.
        while len(set(mains)) < 7:
            mains = sorted(set(mains))
            for n in range(1, 36):
                if n not in mains:
                    mains.append(n)
                    break
            mains = sorted(mains)
        draws.append(
            {
                "draw_number": 1500 + i,
                "draw_date": f"2026-01-{i + 1:02d}",
                "mains": mains,
                "powerball": (i % 20) + 1,
            }
        )
    return draws
