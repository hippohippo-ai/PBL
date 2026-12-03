"""Prize matching and expected value behaviour."""

from __future__ import annotations

import json

import pytest

from config import GAME
from engine.expected_value import ExpectedValueEngine
from engine.matching import Dividend, dividend_map, evaluate_games, prize_map


def _draw(mains, powerball, jackpot=20_000_000.0):
    return {
        "draw_number": 1600,
        "draw_date": "2026-12-03",
        "mains": mains,
        "powerball": powerball,
        "jackpot_advertised": jackpot,
        "dividends_json": None,
    }


def test_evaluate_games_awards_correct_division():
    draw = _draw([1, 2, 3, 4, 5, 6, 7], 9)
    games = [
        {"mains": [1, 2, 3, 4, 5, 6, 7], "powerball": 9},   # Div 1
        {"mains": [1, 2, 3, 4, 5, 6, 33], "powerball": 9},  # 6 + PB -> Div 3
        {"mains": [1, 2, 3, 4, 5, 6, 33], "powerball": 1},  # 6 -> Div 4
        {"mains": [1, 2, 3, 4, 5, 33, 34], "powerball": 9}, # 5 + PB -> Div 5
        {"mains": [1, 2, 3, 4, 5, 33, 34], "powerball": 1}, # 5 -> Div 7
        {"mains": [20, 21, 22, 23, 24, 25, 26], "powerball": 1},  # nothing
    ]
    prizes = {1: 20_000_000.0, 3: 12_000.0, 4: 600.0, 5: 200.0, 7: 55.0}
    scored = evaluate_games(games, draw, prizes)

    divisions = [t["division"] for t in scored["tickets"]]
    assert divisions == [1, 3, 4, 5, 7, None]
    assert scored["prize_total"] == pytest.approx(20_000_000 + 12_000 + 600 + 200 + 55)
    assert scored["best_matches"] == 7
    assert scored["best_division"] == 1
    assert scored["division_counts"] == {1: 1, 3: 1, 4: 1, 5: 1, 7: 1}


def test_prize_map_falls_back_to_advertised_jackpot():
    row = {
        "dividends_json": '[{"division": 2, "prize": 100000.0}]',
        "jackpot_advertised": 30_000_000.0,
    }
    prizes = prize_map(row)
    assert prizes[2] == 100_000.0
    assert prizes[1] == 30_000_000.0


def test_standard_ev_is_negative_at_realistic_jackpots():
    engine = ExpectedValueEngine()
    for jackpot in (5_000_000, 20_000_000, 100_000_000):
        result = engine.standard_ev(10, jackpot=jackpot)
        assert result.cost == pytest.approx(10 * GAME.price_per_game)
        assert result.roi < 0


def test_ev_components_sum_to_expected_return():
    engine = ExpectedValueEngine()
    result = engine.standard_ev(5, jackpot=50_000_000)
    assert sum(row["expected_return"] for row in result.per_division) == pytest.approx(
        result.expected_return
    )
    assert result.expected_value == pytest.approx(result.expected_return - result.cost)


def test_jackpot_sharing_reduces_ev():
    engine = ExpectedValueEngine()
    solo = engine.standard_ev(1, jackpot=40_000_000, div1_shares=1)
    shared = engine.standard_ev(1, jackpot=40_000_000, div1_shares=4)
    assert shared.expected_return < solo.expected_return


def test_break_even_jackpot_is_consistent():
    engine = ExpectedValueEngine()
    games = 10
    jackpot = engine.break_even_jackpot(games, div1_shares=1)
    assert jackpot is not None and jackpot > 0
    result = engine.standard_ev(games, jackpot=jackpot)
    assert result.expected_value == pytest.approx(0.0, abs=1e-3 * result.cost)


def test_powerhit_ev_division_one_term():
    engine = ExpectedValueEngine()
    entries = 3
    jackpot = 60_000_000
    result = engine.powerhit_ev(entries, jackpot=jackpot)
    p1 = engine.prob.powerhit_division_probabilities()[1]
    div1 = next(row for row in result.per_division if row["division"] == 1)
    assert div1["expected_return"] == pytest.approx(entries * p1 * jackpot)
    assert result.games == entries * GAME.powerhit_games
    assert result.cost == pytest.approx(entries * GAME.powerhit_price)


def test_powerhit_ev_equals_twenty_standard_games():
    """A PowerHit is 20 standard games, so its EV must match 20 single games."""
    engine = ExpectedValueEngine()
    single = engine.standard_ev(1, jackpot=40_000_000)
    twenty = engine.standard_ev(20, jackpot=40_000_000)
    powerhit = engine.powerhit_ev(1, jackpot=40_000_000)
    assert powerhit.cost == pytest.approx(twenty.cost)
    assert powerhit.expected_return == pytest.approx(twenty.expected_return, rel=1e-9)
    assert powerhit.expected_return == pytest.approx(20 * single.expected_return, rel=1e-9)


def test_powerhit_win_probability_is_higher_per_entry():
    engine = ExpectedValueEngine()
    standard_p = engine.prob.single_game_prize_probability()
    powerhit_p = engine.prob.powerhit_prize_probability()
    # 20 correlated games beat one game, but nowhere near 20x.
    assert powerhit_p > standard_p
    assert powerhit_p < 20 * standard_p


def test_dividend_map_derives_missing_pool_and_tolerates_missing_fields():
    row = {
        "dividends_json": json.dumps(
            [
                {"division": 2, "prize": 100.0, "winners": 5},
                {"division": 3, "prize": 50.0},
                {"division": 4, "winners": 7},
            ]
        )
    }
    dividends = dividend_map(row)
    assert dividends[2].pool_amount == pytest.approx(500.0)
    assert dividends[2].can_dilute
    assert not dividends[3].can_dilute
    assert not dividends[4].can_dilute


def test_evaluate_games_dilutes_a_division_by_own_winners():
    draw = _draw([1, 2, 3, 4, 5, 6, 7], 9)
    draw["dividends_json"] = json.dumps(
        [{"division": 2, "prize": 100.0, "winners": 4, "pool": 400.0}]
    )
    games = [
        {"mains": [1, 2, 3, 4, 5, 6, 7], "powerball": 1},  # Div 2
        {"mains": [1, 2, 3, 4, 5, 6, 7], "powerball": 2},  # Div 2
    ]
    scored = evaluate_games(
        games, draw, prize_map(draw), dividends=dividend_map(draw)
    )
    assert [t["division"] for t in scored["tickets"]] == [2, 2]
    assert scored["tickets"][0]["prize"] == pytest.approx(400.0 / 6.0)
    assert scored["prize_total"] == pytest.approx(2 * 400.0 / 6.0)
    assert scored["dividend_dilution"][2]["own_winners"] == 2


def test_standard_ev_dilutes_by_conditional_own_winners():
    engine = ExpectedValueEngine()
    dividends = {2: Dividend(2, prize=100.0, winners=4, pool=400.0)}
    result = engine.standard_ev(
        1,
        jackpot=40_000_000.0,
        observed={2: 100.0},
        dividends=dividends,
    )
    row = next(r for r in result.per_division if r["division"] == 2)
    p2 = engine.prob.division_for(2).probability
    # With one game, a win is exactly one extra winner: 400 / (4 + 1).
    assert row["prize_estimate"] == pytest.approx(80.0)
    assert row["expected_return"] == pytest.approx(p2 * 80.0)
    assert row["diluted"]
    assert sum(r["expected_return"] for r in result.per_division) == pytest.approx(
        result.expected_return
    )


def test_powerhit_ev_dilutes_the_19_game_block_conditionally():
    engine = ExpectedValueEngine()
    dividend = Dividend(2, prize=360_612.25, winners=6, pool=2_163_673.50)
    result = engine.powerhit_ev(
        1,
        jackpot=100_000_000.0,
        observed={2: 360_612.25},
        dividends={2: dividend},
    )
    row = next(r for r in result.per_division if r["division"] == 2)
    q = engine.prob.powerhit_division_probabilities()[2]
    expected = q * 19 * dividend.pool_amount / (6 + 19)
    assert row["expected_return"] == pytest.approx(expected)
    # The flat model would overstate the return because all 19 games win together.
    assert row["expected_return"] < 19 * q * 360_612.25


def test_overrides_are_final_and_flow_into_sensitivity_and_break_even():
    engine = ExpectedValueEngine()
    games = 10
    observed = {2: 100.0}
    dividends = {2: Dividend(2, prize=100.0, winners=4, pool=400.0)}
    overrides = {2: 250.0}

    result = engine.standard_ev(
        games,
        jackpot=40_000_000.0,
        observed=observed,
        overrides=overrides,
        dividends=dividends,
    )
    row = next(r for r in result.per_division if r["division"] == 2)
    p2 = engine.prob.division_for(2).probability
    assert row["prize_estimate"] == pytest.approx(250.0)
    assert row["expected_return"] == pytest.approx(games * p2 * 250.0)
    assert not row["diluted"]

    sensitivity = engine.jackpot_sensitivity(
        games,
        [40_000_000.0],
        observed=observed,
        overrides=overrides,
        dividends=dividends,
    )
    assert sensitivity[0]["expected_return"] == pytest.approx(result.expected_return)

    breakeven = engine.break_even_jackpot(
        games,
        observed=observed,
        overrides=overrides,
        dividends=dividends,
    )
    assert breakeven is not None
    at_breakeven = engine.standard_ev(
        games,
        jackpot=breakeven,
        observed=observed,
        overrides=overrides,
        dividends=dividends,
    )
    assert at_breakeven.expected_value == pytest.approx(0.0, abs=1e-6)
