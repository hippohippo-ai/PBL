"""The probability engine must match the operator's published odds exactly."""

from __future__ import annotations

import pytest

from config import GAME
from engine.probability import ProbabilityEngine

# Published by The Lott (and every state operator) for one standard game.
PUBLISHED_ODDS = {
    1: 134_490_400,
    2: 7_078_443,
    3: 686_176,
    4: 36_115,
    5: 16_943,
    6: 1_173,
    7: 892,
    8: 188,
    9: 66,
}

PUBLISHED_COMBINATIONS = {
    1: 1,
    2: 19,
    3: 196,
    4: 3_724,
    5: 7_938,
    6: 114_660,
    7: 150_822,
    8: 716_625,
    9: 2_063_880,
}


@pytest.fixture()
def engine():
    return ProbabilityEngine()


def test_total_outcome_space(engine):
    assert engine.total == 134_490_400
    assert engine.total == GAME.main_combinations * GAME.powerball_pool


def test_division_combination_counts_are_exact(engine):
    for odds in engine.divisions():
        division = odds.division
        assert odds.combinations == PUBLISHED_COMBINATIONS[division], division
        # Published odds are rounded up to a whole number, so the exact value
        # must land within one of the published figure.
        assert abs(odds.one_in - PUBLISHED_ODDS[division]) <= 1.0


def test_combinations_sum_to_any_prize_space(engine):
    total_winning = sum(d.combinations for d in engine.divisions())
    assert total_winning == 3_057_865
    assert engine.single_game_prize_probability() == pytest.approx(
        total_winning / engine.total
    )
    # "Overall odds of winning any prize: 1 in 44"
    assert round(engine.single_game_prize_one_in()) == 44


def test_probabilities_are_a_partition(engine):
    probs = [d.probability for d in engine.divisions()]
    assert sum(probs) + engine.probability_no_prize() == pytest.approx(1.0)


def test_mains_match_probabilities_sum_to_one(engine):
    distribution = engine.mains_match_probabilities()
    assert set(distribution) == set(range(8))
    assert sum(distribution.values()) == pytest.approx(1.0)
    assert distribution[7] == pytest.approx(1 / 6_724_520)


def test_classification_matches_official_rule_table(engine):
    """Division table: 7+PB, 7, 6+PB, 6, 5+PB, 4+PB, 5, 3+PB, 2+PB."""
    from engine.matching import division_for

    expected = {
        (7, True): 1,
        (7, False): 2,
        (6, True): 3,
        (6, False): 4,
        (5, True): 5,
        (4, True): 6,
        (5, False): 7,
        (3, True): 8,
        (2, True): 9,
    }
    for (matches, pb), division in expected.items():
        assert division_for(matches, pb) == division

    # Patterns that pay nothing: four or fewer mains without the Powerball, and
    # anything below two mains even with it.
    for matches, pb in [
        (4, False), (3, False), (2, False), (1, False), (0, False),
        (1, True), (0, True),
    ]:
        assert division_for(matches, pb) is None


def test_powerhit_distribution(engine):
    distribution = engine.powerhit_division_probabilities()
    mains = engine.mains_match_probabilities()
    assert distribution[1] == pytest.approx(mains[7])
    # A PowerHit wins whenever at least two main numbers match. Divisions 1/3/5/6/8/9
    # are mutually exclusive (each is tied to one main-number count).
    exclusive = {1, 3, 5, 6, 8, 9}
    assert sum(distribution[d] for d in exclusive) == pytest.approx(
        sum(mains[m] for m in range(2, 8))
    )
    # Div 2/4/7 are won by the 19 non-Powerball games at 7/6/5 matches.
    counts = engine.powerhit_expected_counts()
    assert counts[2] == pytest.approx(19 * mains[7])
    assert counts[4] == pytest.approx(19 * mains[6])
    assert counts[7] == pytest.approx(19 * mains[5])
    # 20 games must yield the same expected prize count as 20 independent games.
    assert sum(counts.values()) == pytest.approx(20 * engine.single_game_prize_probability())


def test_powerhit_any_prize_counts_each_main_number_once(engine):
    """Divisions sharing a main-number count must not be double-counted."""
    mains = engine.mains_match_probabilities()
    expected = sum(mains[m] for m in range(2, 8))
    assert engine.powerhit_prize_probability() == pytest.approx(expected)
    # Summing the per-division chances double-counts Divisions 1/2, 3/4 and 5/7.
    division_sum = sum(engine.powerhit_division_probabilities().values())
    assert engine.powerhit_prize_probability() < division_sum


def test_multi_game_probability(engine):
    p = engine.single_game_prize_probability()
    assert engine.multi_game_at_least_one_prize(0)["at_least_one_prize"] == 0.0
    one = engine.multi_game_at_least_one_prize(1)["at_least_one_prize"]
    assert one == pytest.approx(p)

    previous = 0.0
    for games in (1, 5, 50, 1000):
        value = engine.multi_game_at_least_one_prize(games)["at_least_one_prize"]
        assert value >= previous
        previous = value
    # The independent-games model is an approximation for distinct tickets, not
    # a strict bound, so no error-bound figure is exposed.
    assert "distinctness_error_bound" not in engine.multi_game_at_least_one_prize(1000)


def test_powerhit_beats_standard_on_division_one_per_entry(engine):
    assert engine.powerhit_division_probabilities()[1] == pytest.approx(1 / 6_724_520)
    # Standard single game Division 1 odds are 20x worse than a PowerHit entry.
    assert (
        engine.division_for(1).probability * GAME.powerball_pool
        == pytest.approx(engine.powerhit_division_probabilities()[1])
    )
