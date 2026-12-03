"""Reproducibility, distinctness and strategy behaviour."""

from __future__ import annotations

import pytest

from config import GAME
from engine.generator import (
    auto_seed,
    generate,
    is_balanced,
    normalise_seed,
    parse_numbers,
)


def test_same_seed_same_numbers(sample_draws):
    a = generate("pure_random", 5, "standard", seed=1234, history=sample_draws)
    b = generate("pure_random", 5, "standard", seed=1234, history=sample_draws)
    assert a.games == b.games
    assert a.seed_int == b.seed_int
    assert a.hist_cutoff_hash == b.hist_cutoff_hash


def test_same_seed_different_strategy_differs(sample_draws):
    a = generate("pure_random", 5, "standard", seed=99, history=sample_draws)
    b = generate("balanced_random", 5, "standard", seed=99, history=sample_draws)
    assert a.games != b.games


def test_different_seed_differs(sample_draws):
    a = generate("pure_random", 5, "standard", seed=1, history=sample_draws)
    b = generate("pure_random", 5, "standard", seed=2, history=sample_draws)
    assert [g["mains"] for g in a.games] != [g["mains"] for g in b.games]


def test_seed_normalisation_is_stable():
    assert normalise_seed("hello")[1] == normalise_seed("hello")[1]
    assert normalise_seed("hello")[1] != normalise_seed("hellp")[1]
    assert normalise_seed(42)[1] == 42
    assert 0 <= auto_seed() < 2**64


def test_tickets_are_well_formed_and_distinct(sample_draws):
    result = generate("pure_random", 40, "standard", seed=7, history=sample_draws)
    seen = set()
    for game in result.games:
        mains = game["mains"]
        assert len(mains) == GAME.main_pick
        assert len(set(mains)) == GAME.main_pick
        assert mains == sorted(mains)
        assert all(1 <= n <= GAME.main_pool for n in mains)
        assert 1 <= game["powerball"] <= GAME.powerball_pool
        key = (tuple(mains), game["powerball"])
        assert key not in seen
        seen.add(key)
    assert result.games_count == 40
    assert result.cost == pytest.approx(40 * GAME.price_per_game, rel=1e-6)


def test_powerhit_covers_every_powerball():
    result = generate("pure_random", 2, "powerhit", seed=11)
    assert result.games_count == 2 * GAME.powerball_pool
    for entry in range(2):
        games = [g for g in result.games if g["entry_index"] == entry]
        assert sorted(g["powerball"] for g in games) == list(
            range(1, GAME.powerball_pool + 1)
        )
        assert len({tuple(g["mains"]) for g in games}) == 1
    assert result.cost == pytest.approx(2 * GAME.powerhit_price, rel=1e-6)


def test_balanced_strategy_respects_constraints(sample_draws):
    result = generate("balanced_random", 30, "standard", seed=3, history=sample_draws)
    for game in result.games:
        assert is_balanced(game["mains"])


def test_anti_popularity_shifts_away_from_birthday_numbers(sample_draws):
    from engine.strategies import popularity_penalty

    anti = generate("anti_popularity", 120, "standard", seed=5, history=sample_draws)
    pure = generate("pure_random", 120, "standard", seed=5, history=sample_draws)
    anti_score = sum(popularity_penalty(g["mains"])["score"] for g in anti.games) / 120
    pure_score = sum(popularity_penalty(g["mains"])["score"] for g in pure.games) / 120
    assert anti_score < pure_score


def test_historical_frequency_depends_on_cutoff(sample_draws):
    early = generate("historical_frequency", 3, "standard", seed=21, history=sample_draws[:4])
    late = generate("historical_frequency", 3, "standard", seed=21, history=sample_draws)
    assert early.hist_cutoff_draw == sample_draws[3]["draw_number"]
    assert late.hist_cutoff_draw == sample_draws[-1]["draw_number"]
    assert early.hist_cutoff_hash != late.hist_cutoff_hash


def test_website_strategies_require_recommendations():
    with pytest.raises(ValueError, match="prediction-source recommendation"):
        generate("website_follow", 1, "standard", seed=1, recommendations=[])


def test_recommendation_driven_strategies(sample_draws):
    recs = [
        {"source_name": "A", "source_slug": "a", "mains": [1, 2, 3, 4, 5, 6, 7],
         "powerball": 9, "fetched_at": "2026-01-01T00:00:00Z"},
        {"source_name": "B", "source_slug": "b", "mains": [7, 8, 9, 10, 11, 12, 13],
         "powerball": 3, "fetched_at": "2026-01-01T00:00:00Z"},
    ]
    follow = generate("website_follow", 1, "standard", seed=1, recommendations=recs)
    assert follow.games[0]["mains"] == [1, 2, 3, 4, 5, 6, 7]
    assert follow.games[0]["powerball"] == 9

    reverse = generate("reverse_prediction", 3, "standard", seed=1, recommendations=recs)
    recommended = set(range(1, 14))
    hits = sum(len(set(g["mains"]) & recommended) for g in reverse.games)
    assert hits < 3 * 7


def test_environment_record_is_complete(sample_draws):
    result = generate("historical_frequency", 2, "standard", seed="abc", history=sample_draws)
    assert result.seed_text == "abc"
    assert result.algorithm == "historical_frequency/standard"
    assert result.algorithm_version
    assert result.prng
    assert result.hist_cutoff_draw == sample_draws[-1]["draw_number"]
    assert result.hist_cutoff_hash
    assert result.hist_snapshot["draws"] == len(sample_draws)
    assert result.params["cutoff_draw"] == sample_draws[-1]["draw_number"]


def test_parse_numbers_validates():
    assert parse_numbers("5 1 3 2 4 7 6") == [1, 2, 3, 4, 5, 6, 7]
    assert parse_numbers("1,2,3,4,5,6,7") == [1, 2, 3, 4, 5, 6, 7]
    with pytest.raises(ValueError):
        parse_numbers("1 2 3")
    with pytest.raises(ValueError):
        parse_numbers("1 2 3 4 5 6 36")
    with pytest.raises(ValueError):
        parse_numbers("1 1 2 3 4 5 6")
