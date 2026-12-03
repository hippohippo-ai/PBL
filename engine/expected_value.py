"""Expected value, ROI and jackpot sensitivity.

Because every Australian Powerball division is pari-mutuel, the per-winner amount
is an estimate.  This module always labels which inputs are observed dividends
and which are assumptions, and it never presents a modelled EV as a forecast.

When a dividend table supplies both the division pool and the observed winner
count, lower divisions are also diluted by the ticket set's own expected winners.
The expectation is taken over the exact match distribution rather than by
dividing by an average winner count, because a PowerHit's 19 non-Powerball games
win together whenever its mains match.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from config import GAME, PRIZE_MODEL_NOTE, GameConfig
from engine.matching import Dividend
from engine.probability import ProbabilityEngine

# Fallback per-division prize figures used only when no observed dividends exist.
# They are typical observed amounts, flagged everywhere as such.
FALLBACK_PRIZES: dict[int, float] = {
    1: 20_000_000.0,
    2: 140_000.0,
    3: 8_200.0,
    4: 480.0,
    5: 175.0,
    6: 75.0,
    7: 45.0,
    8: 19.5,
    9: 11.5,
}


@dataclass
class EVResult:
    bet_type: str
    games: int
    cost: float
    expected_return: float
    expected_value: float
    roi: float
    per_division: list[dict]
    assumptions: dict = field(default_factory=dict)
    prize_model: str = "estimated"
    notes: list[str] = field(default_factory=list)


class ExpectedValueEngine:
    def __init__(
        self,
        game: GameConfig = GAME,
        probability: ProbabilityEngine | None = None,
    ):
        self.game = game
        self.prob = probability or ProbabilityEngine(game)

    # ------------------------------------------------------------------
    # Prize assumptions
    # ------------------------------------------------------------------
    @staticmethod
    def prize_vector(
        observed: dict[int, float] | None = None,
        jackpot: float | None = None,
        div1_shares: int = 1,
        overrides: dict[int, float] | None = None,
    ) -> tuple[dict[int, float], bool]:
        """Per-division expected prize for a single winner.

        ``jackpot`` is split across ``div1_shares`` winners (the modelled number of
        people you would share Division 1 with).  Overrides are final per-winner
        amounts.  Returns (prizes, is_observed).
        """
        observed = observed or {}
        prizes = dict(FALLBACK_PRIZES)
        used_observation = False
        for division, amount in observed.items():
            if amount and amount > 0:
                prizes[int(division)] = float(amount)
                used_observation = True

        if jackpot is not None:
            shares = max(int(div1_shares), 1)
            prizes[1] = float(jackpot) / shares

        if overrides:
            for division, amount in overrides.items():
                prizes[int(division)] = float(amount)
        return prizes, used_observation

    # ------------------------------------------------------------------
    # Own-winner dilution
    # ------------------------------------------------------------------
    @staticmethod
    def _binomial_diluted_return(
        games: int, probability: float, dividend: Dividend
    ) -> float | None:
        """E[W * pool / (observed_winners + W)] for W ~ Binomial(games, p)."""
        if games <= 0 or probability <= 0 or not dividend.can_dilute:
            return None
        pool = dividend.pool_amount
        observed = dividend.observed_winners
        if pool is None or observed is None:
            return None
        if probability >= 1.0:
            return games * pool / (observed + games)

        q = 1.0 - probability
        pmf = q ** games
        total = 0.0
        for winners in range(1, games + 1):
            pmf *= ((games - winners + 1) / winners) * (probability / q)
            total += pmf * winners * pool / (observed + winners)
        return total

    @staticmethod
    def _powerhit_diluted_return(
        entries: int,
        probability: float,
        games_per_win: int,
        dividend: Dividend,
    ) -> float | None:
        """Expected payout when each entry adds ``games_per_win`` winners together.

        For Divisions 2, 4 and 7 the 19 non-Powerball games win as a block, so the
        dilution has to be evaluated conditional on that block occurring. Using
        ``expected winners`` in the denominator would understate it.
        """
        if entries <= 0 or probability <= 0 or not dividend.can_dilute:
            return None
        pool = dividend.pool_amount
        observed = dividend.observed_winners
        if pool is None or observed is None:
            return None
        if probability >= 1.0:
            own = entries * games_per_win
            return own * pool / (observed + own)

        q = 1.0 - probability
        pmf = q ** entries
        total = 0.0
        for hits in range(1, entries + 1):
            pmf *= ((entries - hits + 1) / hits) * (probability / q)
            own = hits * games_per_win
            total += pmf * own * pool / (observed + own)
        return total

    def _diluted_returns(
        self,
        prizes: dict[int, float],
        expected_counts: dict[int, float],
        probabilities: dict[int, float],
        units: int,
        dividends: dict[int, Dividend] | None,
        overrides: dict[int, float] | None,
        bet_type: str,
    ) -> tuple[dict[int, float], dict[int, dict]]:
        returns: dict[int, float] = {}
        applied: dict[int, dict] = {}
        for division, expected_games in expected_counts.items():
            division = int(division)
            flat = float(expected_games) * float(prizes.get(division, 0.0))
            dividend = (dividends or {}).get(division)
            if (
                division == 1
                or (overrides and division in overrides)
                or dividend is None
                or not dividend.can_dilute
            ):
                returns[division] = flat
                continue

            if bet_type == "powerhit":
                games_per_win = 19 if division in (2, 4, 7) else 1
                diluted = self._powerhit_diluted_return(
                    units, probabilities.get(division, 0.0), games_per_win, dividend
                )
            else:
                diluted = self._binomial_diluted_return(
                    units, probabilities.get(division, 0.0), dividend
                )
            if diluted is None:
                returns[division] = flat
            else:
                returns[division] = diluted
                applied[division] = {
                    "observed_winners": dividend.observed_winners,
                    "pool": dividend.pool_amount,
                }
        return returns, applied

    @staticmethod
    def _prize_model(observed_used: bool, dilution: dict[int, dict]) -> str:
        base = (
            "observed dividends + estimated jackpot"
            if observed_used
            else "estimated (no observed dividends for this draw)"
        )
        return base + " + own-winner dilution" if dilution else base

    # ------------------------------------------------------------------
    # Core EV
    # ------------------------------------------------------------------
    def standard_ev(
        self,
        games: int,
        jackpot: float = 20_000_000.0,
        div1_shares: int = 1,
        observed: dict[int, float] | None = None,
        overrides: dict[int, float] | None = None,
        include_lower_divisions: bool = True,
        dividends: dict[int, Dividend] | None = None,
    ) -> EVResult:
        if games < 1:
            raise ValueError("games must be >= 1")
        prizes, observed_used = self.prize_vector(observed, jackpot, div1_shares, overrides)
        cost = games * self.game.price_per_game

        expected_counts = {
            d.division: games * d.probability for d in self.prob.divisions()
        }
        probabilities = {d.division: d.probability for d in self.prob.divisions()}
        returns, dilution = self._diluted_returns(
            prizes,
            expected_counts,
            probabilities,
            games,
            dividends,
            overrides,
            "standard",
        )
        if not include_lower_divisions:
            returns = {1: returns.get(1, 0.0)}
            dilution = {}

        rows = []
        expected = 0.0
        for d in self.prob.divisions():
            contribution = returns.get(d.division, 0.0)
            expected_games = expected_counts[d.division]
            if not include_lower_divisions and d.division != 1:
                contribution = 0.0
                prize_for_row = prizes.get(d.division, 0.0)
            elif expected_games:
                prize_for_row = contribution / expected_games
            else:
                prize_for_row = prizes.get(d.division, 0.0)
            expected += contribution
            rows.append(
                {
                    "division": d.division,
                    "label": d.label,
                    "probability": d.probability,
                    "one_in": d.one_in,
                    "prize_estimate": prize_for_row,
                    "expected_games_hit": expected_games,
                    "expected_return": contribution,
                    "diluted": d.division in dilution,
                }
            )

        return EVResult(
            bet_type="standard",
            games=games,
            cost=cost,
            expected_return=expected,
            expected_value=expected - cost,
            roi=(expected - cost) / cost if cost else 0.0,
            per_division=rows,
            assumptions={
                "jackpot": jackpot,
                "div1_shares": max(int(div1_shares), 1),
                "games": games,
                "price_per_game": self.game.price_per_game,
                "lower_divisions_included": include_lower_divisions,
                "dividend_dilution": dilution,
            },
            prize_model=self._prize_model(observed_used, dilution),
            notes=[PRIZE_MODEL_NOTE],
        )

    def powerhit_ev(
        self,
        entries: int,
        jackpot: float = 20_000_000.0,
        div1_shares: int = 1,
        observed: dict[int, float] | None = None,
        overrides: dict[int, float] | None = None,
        dividends: dict[int, Dividend] | None = None,
    ) -> EVResult:
        """EV of ``entries`` PowerHit entries (each entry = 20 games, PB guaranteed).

        Returned rows carry the expected number of *winning games* per division,
        because one entry can collect several prizes when its mains match 5, 6 or 7.
        """
        if entries < 1:
            raise ValueError("entries must be >= 1")
        prizes, observed_used = self.prize_vector(observed, jackpot, div1_shares, overrides)
        games = entries * self.game.powerhit_games
        cost = games * self.game.price_per_game

        counts = self.prob.powerhit_expected_counts()
        division_probs = self.prob.powerhit_division_probabilities()
        mains_probs = self.prob.mains_match_probabilities()
        expected_counts = {
            d.division: entries * counts.get(d.division, 0.0)
            for d in self.prob.divisions()
        }
        returns, dilution = self._diluted_returns(
            prizes,
            expected_counts,
            division_probs,
            entries,
            dividends,
            overrides,
            "powerhit",
        )

        rows = []
        expected = 0.0
        for d in self.prob.divisions():
            expected_games = expected_counts.get(d.division, 0.0)
            contribution = returns.get(d.division, 0.0)
            expected += contribution
            win_p = division_probs.get(d.division, 0.0)
            rows.append(
                {
                    "division": d.division,
                    "label": d.label,
                    "probability": win_p,
                    "one_in": (1.0 / win_p) if win_p else float("inf"),
                    "prize_estimate": (
                        contribution / expected_games
                        if expected_games
                        else prizes.get(d.division, 0.0)
                    ),
                    "expected_games_hit": expected_games,
                    "expected_return": contribution,
                    "diluted": d.division in dilution,
                }
            )

        return EVResult(
            bet_type="powerhit",
            games=games,
            cost=cost,
            expected_return=expected,
            expected_value=expected - cost,
            roi=(expected - cost) / cost if cost else 0.0,
            per_division=rows,
            assumptions={
                "jackpot": jackpot,
                "div1_shares": max(int(div1_shares), 1),
                "entries": entries,
                "games_per_entry": self.game.powerhit_games,
                "price_per_game": self.game.price_per_game,
                "note": "an entry can collect several prizes: the Powerball game plus each of the 19 other games whose mains match 5, 6 or 7",
                "mains_match_probabilities": mains_probs,
                "dividend_dilution": dilution,
            },
            prize_model=self._prize_model(observed_used, dilution),
            notes=[PRIZE_MODEL_NOTE],
        )

    # ------------------------------------------------------------------
    # Sensitivity
    # ------------------------------------------------------------------
    def jackpot_sensitivity(
        self,
        games: int,
        jackpots: list[float],
        div1_shares: int = 1,
        observed: dict[int, float] | None = None,
        bet_type: str = "standard",
        entries: int | None = None,
        overrides: dict[int, float] | None = None,
        dividends: dict[int, Dividend] | None = None,
    ) -> list[dict]:
        rows = []
        for jackpot in jackpots:
            if bet_type == "powerhit":
                result = self.powerhit_ev(
                    entries or max(games // self.game.powerhit_games, 1),
                    jackpot=jackpot,
                    div1_shares=div1_shares,
                    observed=observed,
                    overrides=overrides,
                    dividends=dividends,
                )
            else:
                result = self.standard_ev(
                    games,
                    jackpot=jackpot,
                    div1_shares=div1_shares,
                    observed=observed,
                    overrides=overrides,
                    dividends=dividends,
                )
            rows.append(
                {
                    "jackpot": jackpot,
                    "cost": result.cost,
                    "expected_return": result.expected_return,
                    "expected_value": result.expected_value,
                    "roi": result.roi,
                }
            )
        return rows

    def break_even_jackpot(
        self,
        games: int,
        div1_shares: int = 1,
        observed: dict[int, float] | None = None,
        overrides: dict[int, float] | None = None,
        dividends: dict[int, Dividend] | None = None,
        bet_type: str = "standard",
        entries: int | None = None,
    ) -> float | None:
        """Jackpot at which the modelled EV crosses zero (still not advice)."""
        p1 = self.prob.division_for(1).probability
        if p1 <= 0:
            return None
        cost = games * self.game.price_per_game
        prizes, _ = self.prize_vector(observed, jackpot=None, overrides=overrides)

        if bet_type == "powerhit":
            units = entries or max(games // self.game.powerhit_games, 1)
            counts = self.prob.powerhit_expected_counts()
            expected_counts = {
                d.division: units * counts.get(d.division, 0.0)
                for d in self.prob.divisions()
            }
            probabilities = self.prob.powerhit_division_probabilities()
        else:
            units = games
            expected_counts = {
                d.division: games * d.probability for d in self.prob.divisions()
            }
            probabilities = {d.division: d.probability for d in self.prob.divisions()}

        returns, _ = self._diluted_returns(
            prizes,
            expected_counts,
            probabilities,
            units,
            dividends,
            overrides,
            bet_type,
        )
        # Return from every division except Division 1, which is solved for below.
        other = sum(value for division, value in returns.items() if division != 1)
        # Solve games*p1*(J/shares) + other = cost
        shares = max(int(div1_shares), 1)
        needed = (cost - other) * shares / (games * p1)
        return needed
