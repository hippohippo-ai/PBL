"""Walk-forward backtesting with explicit look-ahead protection.

For every target draw the generator only receives draws that occurred *before*
it (``history = draws[:i]``).  Prediction strategies only receive
recommendations that were captured for that specific draw, and a draw without a
capture is reported as skipped rather than filled in after the fact.

Statistical comparison is deliberately conservative: per-draw differences are
bootstrapped, and a strategy is never described as better than the baseline
unless the interval excludes zero -- a rare event which short samples cannot
produce.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from config import GAME, BACKTEST_VERSION, GameConfig
from engine.generator import generate, normalise_seed
from engine.matching import dividend_map, evaluate_games, prize_map

WEBSITE_STRATEGIES = {"website_follow", "website_blend", "reverse_prediction"}


@dataclass
class StrategyRun:
    strategy: str
    per_draw: list[dict] = field(default_factory=list)
    skipped: int = 0
    skip_reason: str = ""
    errors: list[str] = field(default_factory=list)

    # --- derived ---------------------------------------------------------
    @property
    def draws_evaluated(self) -> int:
        return len(self.per_draw)

    @property
    def cost(self) -> float:
        return sum(r["cost"] for r in self.per_draw)

    @property
    def returns(self) -> float:
        return sum(r["prize"] for r in self.per_draw)

    @property
    def net(self) -> float:
        return self.returns - self.cost

    @property
    def roi(self) -> float:
        return self.net / self.cost if self.cost else 0.0

    @property
    def mean_best_matches(self) -> float:
        return float(np.mean([r["best_matches"] for r in self.per_draw])) if self.per_draw else 0.0

    @property
    def powerball_hit_rate(self) -> float:
        return (
            float(np.mean([r["powerball_hit"] for r in self.per_draw])) if self.per_draw else 0.0
        )

    @property
    def division_counts(self) -> dict[int, int]:
        counts: dict[int, int] = {}
        for row in self.per_draw:
            for division, n in row["division_counts"].items():
                counts[int(division)] = counts.get(int(division), 0) + int(n)
        return dict(sorted(counts.items()))

    def summary(self) -> dict:
        return {
            "strategy": self.strategy,
            "draws": self.draws_evaluated,
            "skipped": self.skipped,
            "cost": round(self.cost, 2),
            "return": round(self.returns, 2),
            "net": round(self.net, 2),
            "roi": self.roi,
            "mean_best_matches": self.mean_best_matches,
            "powerball_hit_rate": self.powerball_hit_rate,
            "division_counts": self.division_counts,
            "any_prize_draws": sum(1 for r in self.per_draw if r["prize"] > 0),
            "best_division": min(self.division_counts) if self.division_counts else None,
        }


def _seed_for(base_seed, strategy: str, draw_number: int, replicate: int = 0) -> int:
    return normalise_seed(f"{base_seed}:{strategy}:{draw_number}:{replicate}")[1]


def run_backtest(
    draws: list[dict],
    strategies: list[str],
    ticket_count: int = 5,
    bet_type: str = "standard",
    base_seed: int = 2026,
    start_draw: int | None = None,
    end_draw: int | None = None,
    recommendations_by_draw: dict[int, list[dict]] | None = None,
    game: GameConfig = GAME,
) -> dict[int, StrategyRun]:
    """Run every requested strategy over the same draws, tickets and stake."""
    ordered = sorted(draws, key=lambda d: d["draw_number"])
    recommendations_by_draw = recommendations_by_draw or {}

    start = start_draw if start_draw is not None else ordered[0]["draw_number"]
    end = end_draw if end_draw is not None else ordered[-1]["draw_number"]

    results: dict[str, StrategyRun] = {}
    for strategy in strategies:
        run = StrategyRun(strategy=strategy)
        for i, target in enumerate(ordered):
            if target["draw_number"] < start or target["draw_number"] > end:
                continue
            history = ordered[:i]  # strictly earlier draws only
            recs = recommendations_by_draw.get(target["draw_number"], [])
            if strategy in WEBSITE_STRATEGIES and not recs:
                run.skipped += 1
                run.skip_reason = "no prediction capture stored for this draw"
                continue
            try:
                generation = generate(
                    strategy=strategy,
                    ticket_count=ticket_count,
                    bet_type=bet_type,
                    seed=_seed_for(base_seed, strategy, target["draw_number"]),
                    history=history,
                    recommendations=recs,
                )
            except Exception as exc:  # noqa: BLE001 - reported, not hidden
                run.errors.append(f"draw {target['draw_number']}: {exc}")
                continue

            scored = evaluate_games(
                generation.games,
                target,
                prize_map(target),
                game,
                dividends=dividend_map(target),
            )
            run.per_draw.append(
                {
                    "draw_number": target["draw_number"],
                    "draw_date": target["draw_date"],
                    "strategy": strategy,
                    "cost": generation.cost,
                    "prize": scored["prize_total"],
                    "net": scored["prize_total"] - generation.cost,
                    "best_matches": scored["best_matches"],
                    "powerball_hit": scored["best_powerball"],
                    "best_division": scored["best_division"],
                    "division_counts": scored["division_counts"],
                    "seed": generation.seed_text,
                    "cutoff_draw": generation.hist_cutoff_draw,
                }
            )
        results[strategy] = run
    return results


# --------------------------------------------------------------------------- #
# Statistics
# --------------------------------------------------------------------------- #
def bootstrap_mean_ci(
    values, n_boot: int = 4000, alpha: float = 0.05, seed: int = 7
) -> tuple[float, float, float]:
    arr = np.asarray(list(values), dtype=float)
    if arr.size == 0:
        return 0.0, 0.0, 0.0
    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed)))
    idx = rng.integers(0, arr.size, size=(n_boot, arr.size))
    means = arr[idx].mean(axis=1)
    lo, hi = np.percentile(means, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(arr.mean()), float(lo), float(hi)


def paired_comparison(
    strategy_values, baseline_values, n_boot: int = 4000, seed: int = 11
) -> dict:
    """Bootstrap the mean paired difference (strategy - baseline).

    ``p_value`` is the two-sided bootstrap tail probability, i.e. how often the
    resampled mean difference sits on the opposite side of zero.
    """
    a = np.asarray(list(strategy_values), dtype=float)
    b = np.asarray(list(baseline_values), dtype=float)
    n = min(a.size, b.size)
    if n == 0:
        return {"n": 0, "mean_diff": 0.0, "ci_low": 0.0, "ci_high": 0.0, "p_value": 1.0}
    diff = a[:n] - b[:n]
    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed)))
    idx = rng.integers(0, n, size=(n_boot, n))
    means = diff[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    frac_le = float((means <= 0).mean())
    frac_ge = float((means >= 0).mean())
    return {
        "n": int(n),
        "mean_diff": float(diff.mean()),
        "ci_low": float(lo),
        "ci_high": float(hi),
        "p_value": float(min(1.0, 2 * min(frac_le, frac_ge))),
    }


def baseline_replicates(
    draws: list[dict],
    ticket_count: int = 5,
    bet_type: str = "standard",
    base_seed: int = 2026,
    replicates: int = 20,
    start_draw: int | None = None,
    end_draw: int | None = None,
) -> dict:
    """Distribution of a pure-random run, to show how wide 'normal' is."""
    rois, matches = [], []
    for rep in range(replicates):
        ordered = sorted(draws, key=lambda d: d["draw_number"])
        cost = returns = 0.0
        match_list = []
        for i, target in enumerate(ordered):
            if start_draw is not None and target["draw_number"] < start_draw:
                continue
            if end_draw is not None and target["draw_number"] > end_draw:
                continue
            generation = generate(
                strategy="pure_random",
                ticket_count=ticket_count,
                bet_type=bet_type,
                seed=_seed_for(base_seed + 1, "pure_random", target["draw_number"], rep),
                history=ordered[:i],
            )
            scored = evaluate_games(
                generation.games,
                target,
                prize_map(target),
                dividends=dividend_map(target),
            )
            cost += generation.cost
            returns += scored["prize_total"]
            match_list.append(scored["best_matches"])
        rois.append((returns - cost) / cost if cost else 0.0)
        if match_list:
            matches.append(float(np.mean(match_list)))
    return {
        "replicates": replicates,
        "roi_mean": float(np.mean(rois)) if rois else 0.0,
        "roi_ci": (
            float(np.percentile(rois, 2.5)) if rois else 0.0,
            float(np.percentile(rois, 97.5)) if rois else 0.0,
        ),
        "mean_matches_mean": float(np.mean(matches)) if matches else 0.0,
        "mean_matches_sd": float(np.std(matches)) if matches else 0.0,
        "version": BACKTEST_VERSION,
    }
