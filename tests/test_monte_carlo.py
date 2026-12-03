"""Monte Carlo assumptions must be explicit and observation-aware."""

from __future__ import annotations

import numpy as np
import pytest

from engine.matching import Dividend
from engine.monte_carlo import MonteCarloEngine


def test_explicit_jackpot_overrides_observed_division_one():
    engine = MonteCarloEngine()
    result = engine.simulate(
        1,
        100,
        jackpot=123_456_789.0,
        prizes={1: 20_000_000.0, 2: 100.0},
        seed=4,
    )
    assert result.prizes_used[1] == pytest.approx(123_456_789.0)
    assert result.jackpot == pytest.approx(123_456_789.0)


def test_monte_carlo_applies_own_winner_dilution(monkeypatch):
    engine = MonteCarloEngine()
    # Force every simulated game to match seven mains and land in Division 2,
    # so the sampled mean is deterministic and the dilution is easy to assert.
    monkeypatch.setattr(
        engine, "_match_probs", lambda: np.array([0, 0, 0, 0, 0, 0, 0, 1.0])
    )
    divisions = np.zeros((8, 2), dtype=np.int16)
    divisions[7, :] = 2
    monkeypatch.setattr(engine, "_divisions_array", lambda: divisions)

    result = engine.simulate(
        2,
        200,
        jackpot=1_000_000.0,
        prizes={1: 1_000_000.0, 2: 100.0},
        dividends={2: Dividend(2, prize=100.0, winners=4, pool=400.0)},
        seed=9,
    )
    assert result.dilution_applied
    assert result.diluted_divisions[2]["observed_winners"] == 4
    # Both games win, so the pool is split six ways in total: 2 × 400/6.
    assert result.mean_return == pytest.approx(2 * 400.0 / 6.0)
    assert result.max_return == pytest.approx(2 * 400.0 / 6.0)
