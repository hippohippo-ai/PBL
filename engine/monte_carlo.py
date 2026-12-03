"""Monte Carlo simulation of a ticket set.

Purpose: show the shape of outcomes (how often you lose, how lumpy the return is)
for a fixed stake.  The simulator is validated against the closed-form
probabilities in ``engine.probability``; simulation never replaces exact maths.

Two samplers are provided:

* ``simulate`` -- samples each ticket's match pattern from the exact categorical
  distribution.  Fast enough for millions of simulated draws.
* ``simulate_draws`` -- literally draws 7 balls from 35 and 1 from 20, then scores
  the tickets.  Slower, used to prove the fast path is correct.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from config import GAME, GameConfig
from engine.matching import Dividend, division_for
from engine.probability import ProbabilityEngine


@dataclass
class MonteCarloResult:
    simulations: int
    games: int
    cost: float
    any_win_frequency: float
    mean_return: float
    median_return: float
    return_std: float
    min_return: float
    max_return: float
    loss_probability: float
    percentiles: dict
    division_frequencies: dict
    jackpot_wins: int
    exact_any_win_probability: float
    jackpot: float
    seed: int
    sample: list[float]
    dilution_applied: bool = False
    diluted_divisions: dict = field(default_factory=dict)
    prizes_used: dict = field(default_factory=dict)


class MonteCarloEngine:
    def __init__(self, game: GameConfig = GAME, probability: ProbabilityEngine | None = None):
        self.game = game
        self.prob = probability or ProbabilityEngine(game)

    # ------------------------------------------------------------------
    def _match_probs(self) -> np.ndarray:
        probs = self.prob.mains_match_probabilities()
        return np.array([probs[m] for m in range(self.game.main_pick + 1)], dtype=float)

    def _divisions_array(self) -> np.ndarray:
        """division_for(matches, powerball_hit) for every (m, pb) combination."""
        arr = np.zeros((self.game.main_pick + 1, 2), dtype=np.int16)
        for m in range(self.game.main_pick + 1):
            for pb in (0, 1):
                arr[m, pb] = division_for(m, bool(pb), self.game) or 0
        return arr

    def _prize_vector(self, prizes: dict[int, float]) -> np.ndarray:
        vec = np.zeros(10, dtype=float)
        for division, amount in prizes.items():
            if 0 <= int(division) <= 9:
                vec[int(division)] = float(amount or 0.0)
        return vec

    # ------------------------------------------------------------------
    def simulate(
        self,
        games: int,
        simulations: int,
        jackpot: float,
        prizes: dict[int, float] | None = None,
        seed: int = 12345,
        chunk: int = 2_000_000,
        dividends: dict[int, Dividend] | None = None,
    ) -> MonteCarloResult:
        """Simulate independent standard games.

        ``jackpot`` is an explicit, final Division 1 amount and always overrides
        any observed Division 1 prize. When ``dividends`` carries winner counts
        and pools, lower-division payouts are diluted by the simulated ticket
        set's own winners in each draw.

        PowerHit is deliberately not simulated here: its 20 games share one set of
        main numbers, so its outcomes are correlated. The exact expectations for it
        are produced by ``engine.expected_value`` instead of approximated by a
        sampler that would need millions of runs to settle.
        """
        if games < 1 or simulations < 1:
            raise ValueError("games and simulations must be >= 1")
        prizes = dict(prizes or {})
        prizes[1] = float(jackpot)
        dividends = dividends or {}
        for division, dividend in dividends.items():
            if int(division) == 1:
                continue
            if dividend.prize is not None and int(division) not in prizes:
                prizes[int(division)] = float(dividend.prize)

        dilution = {
            int(division): (dividend.pool_amount, dividend.observed_winners)
            for division, dividend in dividends.items()
            if int(division) != 1 and dividend.can_dilute
        }

        rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence(int(seed))))
        match_probs = self._match_probs()
        cdf = np.cumsum(match_probs)
        cdf[-1] = 1.0
        divisions = self._divisions_array()
        prize_vec = self._prize_vector(prizes)
        pb_prob = 1.0 / self.game.powerball_pool
        cost = games * self.game.price_per_game

        totals = np.empty(simulations, dtype=np.float64)
        any_win = np.empty(simulations, dtype=bool)
        div_counts = np.zeros(10, dtype=np.int64)
        jackpot_wins = 0

        for start in range(0, simulations, chunk):
            stop = min(start + chunk, simulations)
            n = stop - start
            matches = np.searchsorted(cdf, rng.random((n, games)), side="right")
            matches = np.clip(matches, 0, self.game.main_pick)
            hit = rng.random((n, games)) < pb_prob

            divs = divisions[matches, hit.astype(np.int8)]
            totals_row = prize_vec[divs].sum(axis=1)
            for division, (pool, observed_winners) in dilution.items():
                own = np.count_nonzero(divs == division, axis=1).astype(float)
                diluted = np.divide(
                    pool,
                    observed_winners + own,
                    out=np.zeros_like(own),
                    where=own > 0,
                )
                # Replace the flat payout for this division with the diluted
                # total for the simulation row.
                totals_row += own * (diluted - prize_vec[division])
            totals[start:stop] = totals_row
            any_win[start:stop] = (divs > 0).any(axis=1)
            div_counts += np.bincount(divs.ravel(), minlength=10)
            jackpot_wins += int((divs == 1).sum())

        percentiles = {
            f"p{q}": float(np.percentile(totals, q)) for q in (1, 5, 25, 50, 75, 95, 99)
        }
        return MonteCarloResult(
            simulations=simulations,
            games=games,
            cost=round(cost, 2),
            any_win_frequency=float(any_win.mean()),
            mean_return=float(totals.mean()),
            median_return=float(np.median(totals)),
            return_std=float(totals.std()),
            min_return=float(totals.min()),
            max_return=float(totals.max()),
            loss_probability=float((totals < cost).mean()),
            percentiles=percentiles,
            division_frequencies={
                d: float(div_counts[d] / (simulations * games)) for d in range(10)
            },
            jackpot_wins=jackpot_wins,
            exact_any_win_probability=1.0
            - (1.0 - self.prob.single_game_prize_probability()) ** games,
            jackpot=jackpot,
            seed=int(seed),
            sample=[float(x) for x in totals[:20000]],
            dilution_applied=bool(dilution),
            diluted_divisions={
                division: {
                    "observed_winners": observed_winners,
                    "pool": pool,
                    "flat_prize": float(prize_vec[division]),
                }
                for division, (pool, observed_winners) in dilution.items()
            },
            prizes_used={int(division): float(amount) for division, amount in prizes.items()},
        )

    # ------------------------------------------------------------------
    def simulate_draws(
        self,
        games: list[dict],
        simulations: int,
        prizes: dict[int, float] | None = None,
        seed: int = 999,
    ) -> dict:
        """Brute-force ball drawing; validates the fast sampler."""
        rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence(int(seed))))
        prizes = dict(prizes or {})
        winning_mains = np.array([sorted(t["mains"]) for t in games])
        winning_pbs = np.array([t["powerball"] for t in games])
        division_counts = np.zeros(10, dtype=np.int64)
        returns = np.zeros(simulations, dtype=float)

        for i in range(simulations):
            draw = rng.choice(self.game.main_pool, size=self.game.main_pick, replace=False) + 1
            pb = int(rng.integers(1, self.game.powerball_pool + 1))
            draw_set = set(int(x) for x in draw)
            for j in range(len(games)):
                matches = len(draw_set & set(int(x) for x in winning_mains[j]))
                div = division_for(matches, int(winning_pbs[j]) == pb, self.game) or 0
                division_counts[div] += 1
                returns[i] += float(prizes.get(div, 0.0))

        return {
            "simulations": simulations,
            "games": len(games),
            "division_counts": division_counts.tolist(),
            "mean_return": float(returns.mean()) if simulations else 0.0,
            "any_win_frequency": float((returns > 0).mean()) if simulations else 0.0,
            "seed": int(seed),
        }
