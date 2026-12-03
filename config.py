"""Central configuration for the Australian Powerball Analytics Workbench.

Every rule that could change (number pools, prices, prize structure) lives here so
that the rest of the code never hard-codes a game parameter.  Values are taken from
The Lott's published game rules for the 7/35 + 1/20 Powerball game and the pricing
introduced with Draw 1538 (6 November 2025).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = Path(os.environ.get("POWERBALL_DB_PATH", DATA_DIR / "powerball.db"))
EXPORT_DIR = DATA_DIR / "exports"
SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"

# --------------------------------------------------------------------------- #
# Game rules (configurable)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class DivisionRule:
    """One prize division, defined by how many main numbers and the Powerball match."""

    division: int
    mains_matched: int
    powerball_matched: bool
    label: str  # human readable, e.g. "6 + Powerball"
    fixed_prize: float | None = None  # None => pari-mutuel (varies per draw)


@dataclass(frozen=True)
class GameConfig:
    name: str = "Australia Powerball"
    main_pool: int = 35
    main_pick: int = 7
    powerball_pool: int = 20

    # Price per single standard game, as advertised by The Lott from Draw 1538.
    # The advertised price includes agent commission; override in the UI if local
    # pricing differs (Lotterywest sets its own price in WA).
    price_per_game: float = 1.575

    # A PowerHit entry is 20 standard games: the same 7 main numbers paired with
    # every one of the 20 possible Powerball numbers.
    powerhit_games: int = 20

    divisions: tuple[DivisionRule, ...] = field(
        default_factory=lambda: (
            DivisionRule(1, 7, True, "7 + Powerball"),
            DivisionRule(2, 7, False, "7"),
            DivisionRule(3, 6, True, "6 + Powerball"),
            DivisionRule(4, 6, False, "6"),
            DivisionRule(5, 5, True, "5 + Powerball"),
            DivisionRule(6, 4, True, "4 + Powerball"),
            DivisionRule(7, 5, False, "5"),
            DivisionRule(8, 3, True, "3 + Powerball"),
            DivisionRule(9, 2, True, "2 + Powerball"),
        )
    )

    # Draw schedule: Powerball is drawn every Thursday.
    draw_weekday: int = 3  # Monday == 0

    @property
    def main_combinations(self) -> int:
        from math import comb

        return comb(self.main_pool, self.main_pick)

    @property
    def total_outcomes(self) -> int:
        """C(35,7) x 20 = 134,490,400."""
        return self.main_combinations * self.powerball_pool

    @property
    def powerhit_price(self) -> float:
        return self.price_per_game * self.powerhit_games


GAME = GameConfig()

# --------------------------------------------------------------------------- #
# Generation / reproducibility
# --------------------------------------------------------------------------- #

# Documented PRNG.  Every experiment stores this string, so a future change to the
# generator is detectable and old experiments stay explainable.
PRNG_NAME = "PCG64 (NumPy bit generator)"
PRNG_LIBRARY = "numpy.random.Generator"
NUMPY_VERSION_PIN = ">=1.26"

GENERATOR_VERSION = "1.1.0"
BACKTEST_VERSION = "1.0.0"

# Repository of strategies.  "tier" drives the badge shown in the UI.
STRATEGIES: dict[str, dict] = {
    "pure_random": {
        "label": "Pure Random",
        "tier": "Baseline",
        "description": "Uniform random draw: every one of the C(35,7) x 20 outcomes is equally likely.",
        "note": "Reference implementation. No strategy can beat these odds on a fair draw.",
    },
    "balanced_random": {
        "label": "Balanced Random",
        "tier": "Experimental",
        "description": "Rejection sampling for a balanced odd/even split, low/high spread and number sum.",
        "note": "Cosmetic only: balancing does NOT change a ticket's chance of winning.",
    },
    "historical_frequency": {
        "label": "Historical Frequency",
        "tier": "Experimental",
        "description": "Samples numbers with weights taken from draw history at or before the data cutoff.",
        "note": "Draws are independent, so past frequency carries no predictive information.",
    },
    "website_follow": {
        "label": "Website Follow",
        "tier": "Experimental",
        "description": "Uses the published recommendation of a prediction site.",
        "note": "A published recommendation has no effect on the draw.",
    },
    "website_blend": {
        "label": "Website Blend",
        "tier": "Experimental",
        "description": "Combines numbers recommended by several sources, weighted by how often they appear.",
        "note": "Combining recommendations does not change the odds.",
    },
    "reverse_prediction": {
        "label": "Reverse Prediction",
        "tier": "Experimental",
        "description": "Deliberately avoids numbers that prediction sites recommend.",
        "note": "Avoiding popular numbers can change prize sharing, never the chance of winning.",
    },
    "anti_popularity": {
        "label": "Anti-Popularity",
        "tier": "Experimental",
        "description": "Avoids human-favourite patterns: birth dates, runs, arithmetic shapes, all-low sets.",
        "note": "Fewer co-winners may raise your share of a pari-mutuel prize. It cannot raise P(win).",
    },
}

STRATEGY_ORDER = list(STRATEGIES.keys())

BET_TYPES = {
    "standard": "Standard games (7 numbers + 1 Powerball per game)",
    "powerhit": "PowerHit (7 numbers x all 20 Powerballs)",
}

# --------------------------------------------------------------------------- #
# Prediction sources
# --------------------------------------------------------------------------- #
# Every entry below was verified to respond and to permit crawling in robots.txt.
# Sources publish frequency-derived "hot" picks rather than a guaranteed single
# ticket, so a recommendation is recorded as a set of preferred main numbers with
# the extraction method kept alongside it.  Parsing is best-effort: a failure is
# recorded as an error and never replaced with invented numbers.

PREDICTION_SOURCES: tuple[dict, ...] = (
    {
        "slug": "lottodeamon",
        "name": "Lotto Deamon",
        "url": "https://www.lottodeamon.com/predictions/au_powerball",
        "kind": "frequency",
        "description": "Hot-number statistical analysis of the last 100 draws.",
    },
    {
        "slug": "lottoster",
        "name": "LottoSter",
        "url": "https://www.lottoster.com/au/powerbal-aust/forecaster",
        "kind": "frequency",
        "description": "Most repeated numbers across the last 25 draws.",
    },
    {
        "slug": "smartlottos",
        "name": "SmartLottos",
        "url": "https://www.smartlottos.com/au/powerball/smart-pick",
        "kind": "frequency",
        "description": "Smart Pick hot/cold/overdue number sets.",
    },
    # Lottery Extreme publishes the same idea but renders its tables client-side;
    # it is deliberately excluded rather than scraped unreliably.
)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT = 25
# Politeness delay between requests to the same host (seconds).
REQUEST_DELAY = 2.0

# --------------------------------------------------------------------------- #
# Honesty / disclaimers used verbatim in the UI
# --------------------------------------------------------------------------- #

DISCLAIMER_SHORT = (
    "Every Powerball draw is an independent random event. No strategy, seed or "
    "prediction here can raise your chance of winning; each standard game has the "
    "same odds. This workbench measures strategies honestly, it does not beat the game."
)

DISCLAIMER_LONG = (
    "This is a statistical experiment workbench, not a prediction service.\n\n"
    "- Every standard game has the same 1 in 134,490,400 chance of winning Division 1.\n"
    "- Choosing numbers by frequency, balance, or website recommendation does not "
    "change the probability that those numbers are drawn.\n"
    "- Avoiding popular numbers can only affect how many people share a pari-mutuel "
    "prize; it never improves the chance of winning.\n"
    "- Expected value is usually negative, but an exceptionally large advertised "
    "jackpot can make the modelled EV positive on paper before sharing, taxes and "
    "the risk of a split. That is not an edge.\n"
    "- Historic performance of a strategy is reported with sample size and confidence "
    "intervals precisely because short-run results are noise."
)

# Default jackpot assumptions for the EV model (used only when live data is absent).
DEFAULT_JACKPOT = 20_000_000.0
DEFAULT_DIV1_SHARES = 1

# Fixed-prize divisions are not fixed in Australian Powerball; every division is
# pari-mutuel.  The EV engine therefore needs per-division prize estimates and
# labels them as estimates.
PRIZE_MODEL_NOTE = (
    "All nine Powerball divisions are pari-mutuel: the per-winner amount is the "
    "division's share of the prize pool divided by the number of winners. Figures "
    "below default to the most recent observed dividends and are ESTIMATES for a "
    "future draw, not guaranteed amounts. When the dividend table records both the "
    "pool and the winner count, the model also shares each lower-division pool with "
    "the winning games in this ticket set."
)
