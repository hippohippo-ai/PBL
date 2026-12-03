"""Exact probability engine.

All division probabilities are derived by counting combinations -- never by
looking at historical draw frequencies.  The total outcome space is

    C(35, 7) x 20 = 134,490,400

which is the denominator for Division 1 and the anchor for every other figure
produced here.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import comb

from config import GAME, GameConfig


@dataclass(frozen=True)
class DivisionOdds:
    division: int
    label: str
    mains_matched: int
    powerball_matched: bool
    combinations: int
    probability: float
    one_in: float

    @property
    def odds_text(self) -> str:
        return f"1 in {self.one_in:,.0f}"


class ProbabilityEngine:
    """Closed-form probabilities for the configured Powerball game."""

    def __init__(self, game: GameConfig = GAME):
        self.game = game
        self.total = game.total_outcomes
        self._division_odds: list[DivisionOdds] | None = None

    # ------------------------------------------------------------------
    # Core counting
    # ------------------------------------------------------------------
    def combination_count(self, mains_matched: int, powerball_matched: bool) -> int:
        """Number of outcomes that produce exactly this match pattern.

        Choose which of your 7 numbers match, choose the non-matching numbers
        from the main numbers you did not select, and (for the Powerball) either
        hit the single drawn Powerball or one of the other 19.
        """
        pick = self.game.main_pick
        pool = self.game.main_pool
        mains = comb(pick, mains_matched) * comb(pool - pick, pick - mains_matched)
        balls = 1 if powerball_matched else (self.game.powerball_pool - 1)
        return mains * balls

    def divisions(self) -> list[DivisionOdds]:
        if self._division_odds is None:
            out: list[DivisionOdds] = []
            for rule in self.game.divisions:
                count = self.combination_count(
                    rule.mains_matched, rule.powerball_matched
                )
                out.append(
                    DivisionOdds(
                        division=rule.division,
                        label=rule.label,
                        mains_matched=rule.mains_matched,
                        powerball_matched=rule.powerball_matched,
                        combinations=count,
                        probability=count / self.total,
                        one_in=self.total / count,
                    )
                )
            self._division_odds = out
        return self._division_odds

    def division_for(self, rule_division: int) -> DivisionOdds:
        for d in self.divisions():
            if d.division == rule_division:
                return d
        raise KeyError(rule_division)

    # ------------------------------------------------------------------
    # Single game
    # ------------------------------------------------------------------
    def single_game_prize_probability(self) -> float:
        return sum(d.probability for d in self.divisions())

    def single_game_prize_one_in(self) -> float:
        return 1.0 / self.single_game_prize_probability()

    def probability_no_prize(self) -> float:
        return 1.0 - self.single_game_prize_probability()

    # ------------------------------------------------------------------
    # Main-number match distribution (used by PowerHit maths)
    # ------------------------------------------------------------------
    def mains_match_probabilities(self) -> dict[int, float]:
        pick, pool = self.game.main_pick, self.game.main_pool
        denom = comb(pool, pick)
        return {m: comb(pick, m) * comb(pool - pick, pick - m) / denom for m in range(pick + 1)}

    # ------------------------------------------------------------------
    # Multiple games
    # ------------------------------------------------------------------
    def multi_game_at_least_one_prize(self, n_games: int) -> dict:
        """Probability of at least one prize across ``n_games`` standard games.

        Exact for games drawn independently (the same combination may repeat).
        Generated ticket sets contain distinct combinations, so this is an
        approximation for them -- not a bound. The expected number of winning
        games is still exact by linearity, regardless of distinctness.
        """
        if n_games < 0:
            raise ValueError("n_games must be >= 0")
        p = self.single_game_prize_probability()
        at_least_one = 1.0 - (1.0 - p) ** n_games
        expected_division_counts = {
            d.division: n_games * d.probability for d in self.divisions()
        }
        return {
            "n_games": n_games,
            "model": "independent games (with replacement)",
            "at_least_one_prize": at_least_one,
            "no_prize": 1.0 - at_least_one,
            "expected_prizes": n_games * p,
            "expected_by_division": expected_division_counts,
        }

    def multi_game_division_expectation(self, n_games: int) -> dict[int, float]:
        return {d.division: n_games * d.probability for d in self.divisions()}

    # ------------------------------------------------------------------
    # PowerHit
    # ------------------------------------------------------------------
    # For a PowerHit the 20 games share one set of main numbers, so all 20 games
    # match the same count ``m``.  The game holding the drawn Powerball wins the
    # "+ Powerball" division; the other 19 games win the no-Powerball division for
    # that same ``m`` -- which pays only for m = 7 (Div 2), 6 (Div 4) and 5
    # (Div 7).  Every division is therefore tied to a single value of m.
    _POWERHIT_DIVISION_M = {
        1: 7, 2: 7,
        3: 6, 4: 6,
        5: 5, 7: 5,
        6: 4,
        8: 3,
        9: 2,
    }

    def powerhit_division_probabilities(self) -> dict[int, float]:
        """Probability that one PowerHit entry wins *at least one* prize in a division."""
        mains = self.mains_match_probabilities()
        return {
            division: mains[m]
            for division, m in self._POWERHIT_DIVISION_M.items()
        }

    def powerhit_expected_counts(self) -> dict[int, float]:
        """Expected number of winning games per division for one PowerHit entry.

        The 19 non-Powerball games win Div 2, 4 or 7 when the mains match 7, 6 or 5,
        so a single entry can collect several prizes at once -- exactly as the
        operator advertises ("chance to win across multiple prize divisions").
        """
        mains = self.mains_match_probabilities()
        return {
            1: mains[7],
            2: 19 * mains[7],
            3: mains[6],
            4: 19 * mains[6],
            5: mains[5],
            6: mains[4],
            7: 19 * mains[5],
            8: mains[3],
            9: mains[2],
        }

    def powerhit_prize_probability(self) -> float:
        """Probability one PowerHit entry wins anything (it needs at least 2 mains).

        The division map deliberately includes both the Powerball game and the 19
        non-Powerball games for the same main-number count. Summing those
        probabilities would double-count 7, 6 and 5 matches; any prize simply
        requires at least two matching main numbers.
        """
        mains = self.mains_match_probabilities()
        return sum(mains[m] for m in range(2, self.game.main_pick + 1))

    def powerhit_at_least_one_prize(self, entries: int) -> float:
        """Independent PowerHit entries with different main numbers."""
        if entries < 0:
            raise ValueError("entries must be >= 0")
        return 1.0 - (1.0 - self.powerhit_prize_probability()) ** entries

    def powerhit_games(self) -> int:
        return self.game.powerhit_games

    # ------------------------------------------------------------------
    # Comparison helper used by the UI
    # ------------------------------------------------------------------
    def compare_bet_types(self, budget: float) -> dict:
        """What the same spend buys as Standard games vs PowerHit entries."""
        price = self.game.price_per_game
        standard_games = int(budget // price)
        powerhit_entries = int(budget // (price * self.game.powerhit_games))

        std = self.multi_game_at_least_one_prize(standard_games) if standard_games else None
        ph_prob = self.powerhit_prize_probability()
        ph_any = (
            1.0 - (1.0 - ph_prob) ** powerhit_entries if powerhit_entries else 0.0
        )
        # A PowerHit wins Division 1 when its 7 mains are the drawn 7 mains, i.e.
        # 1 in C(35,7); distinct entries cannot both win, so the events are disjoint.
        return {
            "budget": budget,
            "standard_games": standard_games,
            "standard_cost": standard_games * price,
            "standard_at_least_one_prize": std["at_least_one_prize"] if std else 0.0,
            "standard_div1_probability": standard_games / self.total if standard_games else 0.0,
            "powerhit_entries": powerhit_entries,
            "powerhit_games": powerhit_entries * self.game.powerhit_games,
            "powerhit_cost": powerhit_entries * price * self.game.powerhit_games,
            "powerhit_at_least_one_prize": ph_any,
            "powerhit_div1_probability": powerhit_entries / self.game.main_combinations,
        }
