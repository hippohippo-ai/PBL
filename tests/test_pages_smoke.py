"""Smoke test: every page renders without raising, against a seeded database."""

from __future__ import annotations

import json

import pytest
from streamlit.testing.v1 import AppTest

from collectors import official_results
from database import db

PAGES = [
    "pages.dashboard",
    "pages.generator",
    "pages.probability",
    "pages.predictions",
    "pages.history",
    "pages.experiments",
    "pages.backtesting",
]

DIVIDENDS = [
    {"division": d, "prize": prize, "winners": 10, "pool": prize * 10}
    for d, prize in {
        1: 100_000_000.0, 2: 360_612.25, 3: 12_683.05, 4: 630.75,
        5: 223.45, 6: 95.7, 7: 58.05, 8: 24.65, 9: 14.35,
    }.items()
]


@pytest.fixture()
def seeded(temp_db):
    for i in range(8):
        mains = sorted({((i * 5 + j * 3) % 35) + 1 for j in range(7)})
        filler = 1
        while len(mains) < 7:
            if filler not in mains:
                mains.append(filler)
            filler += 1
        mains = sorted(mains)
        official_results.store_draw(
            {
                "draw_number": 1590 + i,
                "draw_date": f"2026-11-{i + 1:02d}",
                "mains": mains,
                "powerball": (i % 20) + 1,
                "jackpot_advertised": 20_000_000.0,
                "dividends": DIVIDENDS,
                "source": "seed",
                "source_url": "https://example.invalid",
                "fetched_at": db.utc_now(),
                "is_manual": 1,
            },
            fetch_dividends=False,
        )
    db.execute(
        """INSERT INTO predictions (source_slug, source_name, url, draw_number, mains_json,
               powerball, method, raw_excerpt, is_manual, fetched_at)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        ("seed", "Seed source", "https://example.invalid", 1598,
         json.dumps([1, 5, 9, 14, 22, 28, 33]), 7, "test", "excerpt", 1, db.utc_now()),
    )
    # Avoid a live network call for the advertised jackpot while testing.
    db.set_setting("next_jackpot_json", json.dumps({"jackpot": 30_000_000.0,
                                                    "source_url": "https://example.invalid",
                                                    "fetched_at": db.utc_now()}))
    db.set_setting("next_jackpot_ts", db.utc_now())
    return temp_db


@pytest.mark.parametrize("module_name", PAGES)
def test_page_renders(seeded, module_name):
    # from_function would re-execute only the function body and lose the module's
    # imports, so drive each page through a tiny script that imports it properly.
    app = AppTest.from_string(
        f"import {module_name} as page\npage.render()", default_timeout=60
    )
    app.run()
    assert not app.exception, f"{module_name} raised: {[e.value for e in app.exception]}"


def test_generator_page_generates_on_click(seeded):
    app = AppTest.from_string(
        "from pages import generator\ngenerator.render()", default_timeout=60
    )
    app.run()
    button = [b for b in app.button if b.label == "Generate numbers"]
    assert button, "generate button missing"
    button[0].click().run()
    assert not app.exception, [e.value for e in app.exception]
    # A generation produces a ticket count and cost summary.
    assert any("Total cost" in str(m.value) for m in app.markdown)
