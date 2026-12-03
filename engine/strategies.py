"""Strategy helpers and prediction-recommendation aggregation.

Nothing in this module claims an edge.  It only turns recommendation captures
into number sets so that the experiment tracker can measure them later.
"""

from __future__ import annotations

from collections import Counter
from typing import Iterable, Sequence

import numpy as np

from config import GAME, STRATEGIES


def strategy_label(slug: str) -> str:
    return STRATEGIES.get(slug, {}).get("label", slug)


def strategy_note(slug: str) -> str:
    return STRATEGIES.get(slug, {}).get("note", "")


def strategy_tier(slug: str) -> str:
    return STRATEGIES.get(slug, {}).get("tier", "Experimental")


# --------------------------------------------------------------------------- #
# Recommendation aggregation
# --------------------------------------------------------------------------- #
def flatten_recommendations(recommendations: Sequence[dict]) -> list[int]:
    """All main numbers mentioned by any source (with repeats preserved)."""
    out: list[int] = []
    for rec in recommendations:
        out.extend(int(n) for n in rec.get("mains", []))
    return out


def recommendation_counts(recommendations: Sequence[dict]) -> Counter:
    """How many sources recommended each main number."""
    counts: Counter = Counter()
    for rec in recommendations:
        for n in set(int(x) for x in rec.get("mains", [])):
            counts[n] += 1
    return counts


def powerball_counts(recommendations: Sequence[dict]) -> Counter:
    counts: Counter = Counter()
    for rec in recommendations:
        pb = rec.get("powerball")
        if pb:
            counts[int(pb)] += 1
    return counts


def ranked_numbers(recommendations: Sequence[dict]) -> list[tuple[int, int]]:
    """(number, source_count) sorted by consensus then by number."""
    counts = recommendation_counts(recommendations)
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))


def follow_set(recommendations: Sequence[dict], index: int = 0) -> list[int]:
    """Adopt one source's recommendation directly, padded to 7 numbers.

    If a source publishes more than 7 candidates the first 7 in its published
    order are taken; if it publishes fewer, the remaining slots are filled from
    the blended consensus, and only then from the lowest unpublished numbers.
    Padding is recorded by the caller so the ticket stays explainable.
    """
    recs = [r for r in recommendations if r.get("mains")]
    if not recs:
        raise ValueError("no recommendations available")
    rec = recs[index % len(recs)]
    picked = list(dict.fromkeys(int(n) for n in rec["mains"]))[: GAME.main_pick]

    if len(picked) < GAME.main_pick:
        for number, _ in ranked_numbers(recs):
            if number not in picked:
                picked.append(number)
            if len(picked) == GAME.main_pick:
                break
    if len(picked) < GAME.main_pick:
        for number in range(1, GAME.main_pool + 1):
            if number not in picked:
                picked.append(number)
            if len(picked) == GAME.main_pick:
                break
    return sorted(picked)


def blend_weights(recommendations: Sequence[dict], pool: int = GAME.main_pool) -> np.ndarray:
    """Consensus weight per number: 1 base vote plus one per recommending source."""
    counts = recommendation_counts(recommendations)
    return np.array([1.0 + float(counts.get(n, 0)) for n in range(1, pool + 1)], dtype=float)


def reverse_weights(recommendations: Sequence[dict], pool: int = GAME.main_pool) -> np.ndarray:
    """Inverse-consensus weight: strongly avoids numbers every source recommends."""
    counts = recommendation_counts(recommendations)
    return np.array(
        [1.0 / (1.0 + 2.0 * float(counts.get(n, 0))) for n in range(1, pool + 1)],
        dtype=float,
    )


def recommended_powerball(recommendations: Sequence[dict], avoid: bool = False) -> int | None:
    counts = powerball_counts(recommendations)
    if not counts:
        return None
    if avoid:
        best = max(range(1, GAME.powerball_pool + 1), key=lambda n: (counts.get(n, 0), -n))
        return best
    return max(range(1, GAME.powerball_pool + 1), key=lambda n: (counts.get(n, 0), -n))


def avoid_powerball(recommendations: Sequence[dict]) -> int | None:
    counts = powerball_counts(recommendations)
    if not counts:
        return None
    return min(range(1, GAME.powerball_pool + 1), key=lambda n: (counts.get(n, 0), n))


def overlap_matrix(recommendations: Sequence[dict]) -> list[list[int]]:
    """Pairwise count of shared main numbers between every pair of sources."""
    sets = [set(int(x) for x in r.get("mains", [])) for r in recommendations]
    return [[len(a & b) for b in sets] for a in sets]


def recommendation_summary(recommendations: Sequence[dict]) -> list[dict]:
    rows = []
    for rec in recommendations:
        mains = [int(n) for n in rec.get("mains", [])]
        rows.append(
            {
                "source": rec.get("source_name", rec.get("source_slug", "?")),
                "numbers": " ".join(f"{n:02d}" for n in mains),
                "powerball": rec.get("powerball"),
                "updated": rec.get("fetched_at", ""),
                "url": rec.get("url", ""),
                "method": rec.get("method", ""),
                "is_manual": bool(rec.get("is_manual", 0)),
            }
        )
    return rows


# --------------------------------------------------------------------------- #
# Scheduled-number patterns (used by the anti-popularity detector)
# --------------------------------------------------------------------------- #
def popularity_penalty(mains: Iterable[int]) -> dict:
    """Heuristic 'how human is this ticket' score.  Purely descriptive.

    Factors: numbers <= 31 (birth dates), numbers <= 12 (months), long runs,
    all-low sets, and repeated last digits.
    """
    nums = sorted(int(n) for n in mains)
    low = sum(1 for n in nums if n <= 31)
    months = sum(1 for n in nums if n <= 12)
    runs = 0
    best_run = 1
    for a, b in zip(nums, nums[1:]):
        runs = runs + 1 if b - a == 1 else 0
        best_run = max(best_run, runs + 1)
    all_low = max(nums) <= 31
    digits = Counter(n % 10 for n in nums)
    repeated_digit = max(digits.values()) >= 3

    score = 0.0
    score += 0.35 * low / len(nums)
    score += 0.15 * months / len(nums)
    score += 0.2 if best_run >= 3 else 0.0
    score += 0.2 if all_low else 0.0
    score += 0.1 if repeated_digit else 0.0
    return {
        "score": round(min(score, 1.0), 3),
        "birthday_numbers": low,
        "month_numbers": months,
        "longest_run": best_run,
        "all_in_birthday_range": all_low,
        "repeated_last_digit": repeated_digit,
    }
