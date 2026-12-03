"""Backtests must never see the future, and comparisons must be coherent."""

from __future__ import annotations

import pytest

from engine import backtesting as bt
from engine.generator import generate


def test_no_look_ahead(sample_draws):
    runs = bt.run_backtest(
        sample_draws,
        ["pure_random", "balanced_random", "historical_frequency"],
        ticket_count=3,
        start_draw=sample_draws[3]["draw_number"],
        end_draw=sample_draws[-1]["draw_number"],
    )
    for strategy, run in runs.items():
        assert run.per_draw, strategy
        for row in run.per_draw:
            # The generator saw only draws strictly before the target.
            assert row["cutoff_draw"] is not None
            assert row["cutoff_draw"] < row["draw_number"]


def test_same_period_and_stake_for_every_strategy(sample_draws):
    runs = bt.run_backtest(
        sample_draws,
        ["pure_random", "balanced_random"],
        ticket_count=4,
        start_draw=sample_draws[2]["draw_number"],
        end_draw=sample_draws[-1]["draw_number"],
    )
    draws = {r["draw_number"] for r in runs["pure_random"].per_draw}
    assert draws == {r["draw_number"] for r in runs["balanced_random"].per_draw}
    assert runs["pure_random"].cost == pytest.approx(runs["balanced_random"].cost)
    assert runs["pure_random"].draws_evaluated == 8


def test_website_strategies_skip_without_captures(sample_draws):
    runs = bt.run_backtest(
        sample_draws,
        ["website_follow"],
        ticket_count=2,
        start_draw=sample_draws[0]["draw_number"],
        end_draw=sample_draws[-1]["draw_number"],
    )
    run = runs["website_follow"]
    assert run.draws_evaluated == 0
    assert run.skipped == len(sample_draws)
    assert "no prediction capture" in run.skip_reason


def test_website_strategies_use_stored_captures(sample_draws):
    target = sample_draws[-1]["draw_number"]
    recs = {
        target: [
            {"source_slug": "a", "source_name": "A", "mains": [1, 2, 3, 4, 5, 6, 7],
             "powerball": 3, "fetched_at": "2026-01-01T00:00:00Z"},
        ]
    }
    runs = bt.run_backtest(
        sample_draws,
        ["website_follow"],
        ticket_count=1,
        start_draw=sample_draws[0]["draw_number"],
        end_draw=target,
        recommendations_by_draw=recs,
    )
    assert runs["website_follow"].draws_evaluated == 1


def test_backtest_is_reproducible(sample_draws):
    a = bt.run_backtest(sample_draws, ["pure_random"], ticket_count=3, base_seed=42)
    b = bt.run_backtest(sample_draws, ["pure_random"], ticket_count=3, base_seed=42)
    assert [r["seed"] for r in a["pure_random"].per_draw] == [
        r["seed"] for r in b["pure_random"].per_draw
    ]
    assert a["pure_random"].returns == pytest.approx(b["pure_random"].returns)


def test_paired_comparison_of_identical_series_is_zero():
    values = [1, 2, 3, 4, 5, 6, 7, 8]
    result = bt.paired_comparison(values, values)
    assert result["mean_diff"] == pytest.approx(0.0)
    assert result["p_value"] == pytest.approx(1.0)


def test_bootstrap_ci_brackets_the_mean():
    mean, low, high = bt.bootstrap_mean_ci([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    assert low <= mean <= high
    assert low < high


def test_generation_is_deterministic_for_a_given_target(sample_draws):
    """The seed for a draw depends only on the base seed, strategy and draw number."""
    first = generate(
        "pure_random", 3, "standard", seed=bt._seed_for(2026, "pure_random", 1505),
        history=sample_draws[:5],
    )
    second = generate(
        "pure_random", 3, "standard", seed=bt._seed_for(2026, "pure_random", 1505),
        history=sample_draws[:5],
    )
    assert first.games == second.games
