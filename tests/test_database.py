"""Database integrity: validation, de-duplication and immutability."""

from __future__ import annotations

import json
import sqlite3

import pytest

from collectors import official_results
from config import GAME
from database import db
from engine.generator import generate
from services import experiment_tracker


def _record(draw_number=1600, mains=None, powerball=9, dividends=True):
    awards = [
        {"division": 1, "prize": 20_000_000.0, "winners": 1, "pool": 20_000_000.0},
        {"division": 2, "prize": 100_000.0, "winners": 5, "pool": 500_000.0},
    ]
    return {
        "draw_number": draw_number,
        "draw_date": "2026-12-03",
        "mains": mains or [1, 2, 3, 4, 5, 6, 7],
        "powerball": powerball,
        "jackpot_advertised": 20_000_000.0,
        "dividends": awards if dividends else [],
        "source": "test",
        "source_url": "https://example.invalid",
        "fetched_at": db.utc_now(),
        "is_manual": 1,
    }


def test_schema_creates_tables(temp_db):
    tables = {
        row["name"]
        for row in db.query_rows("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert {"draws", "experiments", "experiment_results", "predictions", "data_updates"} <= tables


def test_store_draw_is_idempotent(temp_db):
    inserted, updated = official_results.store_draw(_record(), fetch_dividends=False)
    assert (inserted, updated) == (True, False)

    inserted, updated = official_results.store_draw(_record(), fetch_dividends=False)
    assert (inserted, updated) == (False, True)
    count = db.query_one("SELECT COUNT(*) AS n FROM draws")["n"]
    assert count == 1


def test_invalid_draw_is_rejected(temp_db):
    with pytest.raises(ValueError):
        official_results.store_draw(_record(mains=[1, 2, 3, 4, 5, 6, 36]), fetch_dividends=False)
    with pytest.raises(ValueError):
        official_results.store_draw(_record(mains=[1, 2, 3, 4, 5, 6, 6]), fetch_dividends=False)
    with pytest.raises(ValueError):
        official_results.store_draw(_record(powerball=21), fetch_dividends=False)


def test_dividends_and_jackpot_are_distinguished(temp_db):
    official_results.store_draw(_record(), fetch_dividends=False)
    row = db.query_one("SELECT * FROM draws WHERE draw_number = 1600")
    assert row["jackpot_advertised"] == 20_000_000.0
    assert row["div1_prize"] == 20_000_000.0
    assert row["div1_winners"] == 1
    assert row["jackpot_won"] == pytest.approx(20_000_000.0)
    dividends = json.loads(row["dividends_json"])
    assert dividends[0]["division"] == 1


def test_experiment_is_immutable(temp_db):
    result = generate("pure_random", 2, "standard", seed=77)
    experiment_id = experiment_tracker.save_experiment(result, 1600, "2026-12-03")

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "UPDATE experiments SET numbers_json = '[]' WHERE experiment_id = ?",
            (experiment_id,),
        )
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "UPDATE experiments SET seed = '999' WHERE experiment_id = ?", (experiment_id,)
        )


def test_duplicate_experiment_id_is_rejected(temp_db):
    result = generate("pure_random", 1, "standard", seed=5)
    experiment_id = experiment_tracker.save_experiment(result, 1600, "2026-12-03")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """INSERT INTO experiments (experiment_id, created_at, strategy, bet_type,
                   ticket_count, games_count, cost, prng, algorithm, algorithm_version,
                   numbers_json)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (experiment_id, db.utc_now(), "pure_random", "standard", 1, 1, 1.575,
             "PCG64", "pure_random/standard", "1.1.0", "[]"),
        )


def test_settlement_matches_the_real_draw(temp_db):
    official_results.store_draw(_record(), fetch_dividends=False)
    result = generate("pure_random", 1, "standard", seed=1)
    result.games = [{"mains": [1, 2, 3, 4, 5, 6, 7], "powerball": 9}]
    result.games_count = 1
    result.cost = round(GAME.price_per_game, 2)
    experiment_id = experiment_tracker.save_experiment(result, 1600, "2026-12-03")

    scored = experiment_tracker.settle_experiment(experiment_id)
    assert scored["best_matches"] == 7
    assert scored["best_powerball"] == 1
    assert scored["best_division"] == 1
    # The observed draw had one Division 1 winner; adding this hypothetical
    # ticket splits the same pool between two winners.
    assert scored["prize_total"] == pytest.approx(10_000_000.0)

    stats = experiment_tracker.strategy_stats()
    assert not stats.empty
    assert stats.iloc[0]["experiments"] == 1

    totals = experiment_tracker.lifetime_totals()
    assert totals["net"] == pytest.approx(10_000_000.0 - result.cost)


def test_draw_correction_is_audited(temp_db):
    official_results.store_draw(_record(), fetch_dividends=False)
    result = official_results.correct_draw(
        1600,
        mains=[2, 3, 4, 5, 6, 7, 8],
        powerball=11,
        reason="typo in the import",
    )
    assert result["previous"]["mains"] == [1, 2, 3, 4, 5, 6, 7]

    row = db.query_one("SELECT * FROM draws WHERE draw_number = 1600")
    assert json.loads(row["mains_json"]) == [2, 3, 4, 5, 6, 7, 8]
    assert row["powerball"] == 11
    assert "typo in the import" in row["notes"]
    assert "previous" in row["notes"]
    log = db.query_one(
        "SELECT message FROM data_updates WHERE source = 'correction' ORDER BY id DESC LIMIT 1"
    )
    assert "corrected" in log["message"]

    with pytest.raises(ValueError):
        official_results.correct_draw(4242, mains=[1, 2, 3, 4, 5, 6, 7])
    with pytest.raises(ValueError):
        official_results.correct_draw(1600, mains=[1, 2, 3, 4, 5, 6, 6])


def test_unsettled_experiment_stays_open(temp_db):
    result = generate("pure_random", 1, "standard", seed=2)
    experiment_id = experiment_tracker.save_experiment(result, 1999, "2027-01-07")
    assert experiment_tracker.settle_experiment(experiment_id) is None
    assert experiment_tracker.settle_all_pending() == []
    row = db.query_one(
        "SELECT status FROM experiments WHERE experiment_id = ?", (experiment_id,)
    )
    assert row["status"] == "open"
