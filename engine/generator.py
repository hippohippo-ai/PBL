"""Deterministic ticket generation.

Reproducibility contract
------------------------
The same ``seed`` alone is not enough to reproduce a ticket: the strategy, its
version, the ticket count, the bet type and the *historical data cutoff* all
change the output.  Every generation therefore returns a full environment record
(seed, PRNG, algorithm id, algorithm version, cutoff draw, cutoff hash and all
parameters) which the experiment tracker stores verbatim.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np

from config import (
    GAME,
    GENERATOR_VERSION,
    PRNG_LIBRARY,
    PRNG_NAME,
)
from engine.strategies import (
    avoid_powerball,
    blend_weights,
    follow_set,
    popularity_penalty,
    recommendation_counts,
    recommended_powerball,
    reverse_weights,
)

SEED_SPACE = 2**64


# --------------------------------------------------------------------------- #
# Seeding
# --------------------------------------------------------------------------- #
def normalise_seed(seed_input) -> tuple[str, int]:
    """Turn a user seed into (text, 64-bit integer).

    Integers are used as-is.  Arbitrary strings are mapped through SHA-256 so the
    mapping is stable across runs, platforms and Python versions (unlike
    ``hash()``, which is salted per process).
    """
    if seed_input is None or str(seed_input).strip() == "":
        raise ValueError("seed must not be empty")
    text = str(seed_input).strip()
    try:
        value = int(text)
    except ValueError:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        value = int.from_bytes(digest[:8], "big")
    value %= SEED_SPACE
    return text, value


def auto_seed() -> int:
    """Cryptographically strong seed from OS entropy (never the clock alone)."""
    return secrets.randbits(64)


def make_rng(seed_int: int) -> np.random.Generator:
    """PCG64 generator.  Documented in every experiment record."""
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(int(seed_int))))


# --------------------------------------------------------------------------- #
# History features (cutoff-safe)
# --------------------------------------------------------------------------- #
def cutoff_hash(draws: list[dict]) -> str:
    """Stable fingerprint of the history visible at generation time."""
    h = hashlib.sha256()
    for d in sorted(draws, key=lambda x: x["draw_number"]):
        mains = ",".join(str(n) for n in sorted(d["mains"]))
        h.update(f"{d['draw_number']}|{d['draw_date']}|{mains}|{d['powerball']}\n".encode())
    return h.hexdigest()[:16]


def history_snapshot(draws: list[dict]) -> dict:
    """Frequency statistics that the generation was based on (for the audit trail)."""
    if not draws:
        return {"draws": 0, "main_counts": {}, "powerball_counts": {}}
    mains: Counter = Counter()
    pbs: Counter = Counter()
    for d in draws:
        mains.update(int(n) for n in d["mains"])
        pbs[int(d["powerball"])] += 1
    return {
        "draws": len(draws),
        "first_draw": min(d["draw_number"] for d in draws),
        "last_draw": max(d["draw_number"] for d in draws),
        "main_counts": {str(k): v for k, v in sorted(mains.items())},
        "powerball_counts": {str(k): v for k, v in sorted(pbs.items())},
    }


def frequency_weights(draws: list[dict], pool: int, key: str) -> np.ndarray:
    """Laplace-smoothed frequency weights (never zero)."""
    counts = Counter()
    for d in draws:
        if key == "main":
            counts.update(int(n) for n in d["mains"])
        else:
            counts.update([int(d["powerball"])])
    return np.array([1.0 + counts.get(n, 0) for n in range(1, pool + 1)], dtype=float)


# --------------------------------------------------------------------------- #
# Sampling primitives
# --------------------------------------------------------------------------- #
def weighted_sample(rng: np.random.Generator, weights: np.ndarray, k: int) -> list[int]:
    """Distinct weighted sample without replacement via Gumbel top-k.

    Uses only uniform draws from the generator, so the result is stable for a
    given PCG64 stream (a plain ``choice(p=...)`` implementation could change
    between library versions).
    """
    w = np.asarray(weights, dtype=float)
    if np.any(w <= 0):
        w = np.clip(w, 1e-12, None)
    u = rng.random(len(w))
    u = np.clip(u, 1e-12, 1 - 1e-12)
    keys = np.log(w) - np.log(-np.log(u))
    idx = np.argsort(-keys)[:k]
    return sorted(int(i) + 1 for i in idx)


def uniform_combination(rng: np.random.Generator, pool: int, k: int) -> list[int]:
    return sorted(int(x) + 1 for x in rng.choice(pool, size=k, replace=False))


# --------------------------------------------------------------------------- #
# Pattern constraints
# --------------------------------------------------------------------------- #
def is_balanced(nums: list[int], pool: int = GAME.main_pool) -> bool:
    odd = sum(1 for n in nums if n % 2)
    low = sum(1 for n in nums if n <= pool // 2)
    total = sum(nums)
    run = 1
    longest = 1
    for a, b in zip(sorted(nums), sorted(nums)[1:]):
        run = run + 1 if b - a == 1 else 1
        longest = max(longest, run)
    return (
        odd in (3, 4)
        and low in (3, 4)
        and 100 <= total <= 152
        and longest <= 2
    )


def is_unpopular(nums: list[int]) -> bool:
    penalty = popularity_penalty(nums)
    months = penalty["month_numbers"]
    return penalty["longest_run"] <= 2 and months <= 3 and sum(nums) >= 105


# --------------------------------------------------------------------------- #
# Result container
# --------------------------------------------------------------------------- #
@dataclass
class GenerationResult:
    games: list[dict]
    strategy: str
    bet_type: str
    ticket_count: int
    games_count: int
    cost: float
    seed_text: str
    seed_int: int
    params: dict = field(default_factory=dict)
    recommendations: list[dict] = field(default_factory=list)
    hist_snapshot: dict = field(default_factory=dict)
    hist_cutoff_draw: int | None = None
    hist_cutoff_hash: str | None = None
    warnings: list[str] = field(default_factory=list)
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    )

    @property
    def prng(self) -> str:
        return PRNG_NAME

    @property
    def algorithm(self) -> str:
        return f"{self.strategy}/{self.bet_type}"

    @property
    def algorithm_version(self) -> str:
        return GENERATOR_VERSION

    def main_sets(self) -> list[list[int]]:
        return [list(g["mains"]) for g in self.games]


# --------------------------------------------------------------------------- #
# Generation
# --------------------------------------------------------------------------- #
_MAX_DEDUPE_ATTEMPTS = 5000


def _draw_main_set(
    rng: np.random.Generator,
    strategy: str,
    history: list[dict],
    recommendations: list[dict],
    source_index: int,
    weights_cache: dict,
) -> list[int]:
    if strategy == "pure_random":
        return uniform_combination(rng, GAME.main_pool, GAME.main_pick)

    if strategy == "balanced_random":
        for _ in range(_MAX_DEDUPE_ATTEMPTS):
            candidate = uniform_combination(rng, GAME.main_pool, GAME.main_pick)
            if is_balanced(candidate):
                return candidate
        return uniform_combination(rng, GAME.main_pool, GAME.main_pick)

    if strategy == "historical_frequency":
        if "main" not in weights_cache:
            weights_cache["main"] = frequency_weights(history, GAME.main_pool, "main")
        return weighted_sample(rng, weights_cache["main"], GAME.main_pick)

    if strategy == "website_follow":
        return follow_set(recommendations, source_index)

    if strategy == "website_blend":
        if "blend" not in weights_cache:
            weights_cache["blend"] = blend_weights(recommendations, GAME.main_pool)
        return weighted_sample(rng, weights_cache["blend"], GAME.main_pick)

    if strategy == "reverse_prediction":
        if "reverse" not in weights_cache:
            weights_cache["reverse"] = reverse_weights(recommendations, GAME.main_pool)
        return weighted_sample(rng, weights_cache["reverse"], GAME.main_pick)

    if strategy == "anti_popularity":
        if "anti" not in weights_cache:
            base = np.array(
                [1.0 if n > 31 else 0.45 for n in range(1, GAME.main_pool + 1)], dtype=float
            )
            weights_cache["anti"] = base
        for _ in range(_MAX_DEDUPE_ATTEMPTS):
            candidate = weighted_sample(rng, weights_cache["anti"], GAME.main_pick)
            if is_unpopular(candidate):
                return candidate
        return weighted_sample(rng, weights_cache["anti"], GAME.main_pick)

    raise ValueError(f"unknown strategy: {strategy}")


def _draw_powerball(
    rng: np.random.Generator,
    strategy: str,
    history: list[dict],
    recommendations: list[dict],
    weights_cache: dict,
    source_index: int = 0,
) -> int:
    pool = GAME.powerball_pool
    if strategy == "historical_frequency" and history:
        if "pb" not in weights_cache:
            weights_cache["pb"] = frequency_weights(history, pool, "powerball")
        return weighted_sample(rng, weights_cache["pb"], 1)[0]
    if strategy == "website_follow":
        # Follow means adopting one source, so use that source's own Powerball.
        if recommendations:
            chosen = recommendations[source_index % len(recommendations)]
            if chosen.get("powerball"):
                return int(chosen["powerball"])
        candidate = recommended_powerball(recommendations)
        if candidate:
            return candidate
    if strategy == "website_blend":
        candidate = recommended_powerball(recommendations)
        if candidate:
            return candidate
    if strategy == "reverse_prediction":
        candidate = avoid_powerball(recommendations)
        if candidate:
            return candidate
    return int(rng.integers(1, pool + 1))


def generate(
    strategy: str,
    ticket_count: int,
    bet_type: str = "standard",
    seed=None,
    history: list[dict] | None = None,
    recommendations: list[dict] | None = None,
    extra_params: dict | None = None,
) -> GenerationResult:
    """Generate reproducible tickets.

    ``history`` must already be restricted to the data cutoff -- callers pass only
    draws that existed before the target draw, which is what keeps backtests free
    of look-ahead bias.
    """
    if ticket_count < 1:
        raise ValueError("ticket_count must be >= 1")
    if bet_type not in ("standard", "powerhit"):
        raise ValueError("bet_type must be 'standard' or 'powerhit'")

    history = history or []
    recommendations = recommendations or []
    weights_cache: dict = {}
    warnings: list[str] = []

    if strategy in ("website_follow", "website_blend", "reverse_prediction"):
        if not recommendations:
            raise ValueError(
                "this strategy needs at least one prediction-source recommendation"
            )
        if strategy == "website_follow" and len(recommendations) < ticket_count:
            warnings.append(
                "Fewer recommendations than tickets: sources are reused, so some "
                "tickets repeat a source's numbers with a different Powerball."
            )
    if strategy == "historical_frequency" and not history:
        warnings.append(
            "No draw history at the cutoff: frequency weights fall back to uniform."
        )

    if seed is None:
        seed_text, seed_int = normalise_seed(auto_seed())
    else:
        seed_text, seed_int = normalise_seed(seed)
    rng = make_rng(seed_int)

    games: list[dict] = []
    seen_mains: set[tuple] = set()
    seen_full: set[tuple] = set()

    if bet_type == "powerhit":
        entry = 0
        attempts = 0
        while entry < ticket_count and attempts < _MAX_DEDUPE_ATTEMPTS:
            attempts += 1
            mains = _draw_main_set(
                rng, strategy, history, recommendations, entry, weights_cache
            )
            if tuple(mains) in seen_mains:
                continue
            seen_mains.add(tuple(mains))
            for pb in range(1, GAME.powerball_pool + 1):
                games.append({"mains": mains, "powerball": pb, "entry_index": entry})
            entry += 1
        if entry < ticket_count:
            warnings.append(
                f"Only {entry} distinct PowerHit entries could be built; "
                "the rest were identical and skipped."
            )
    else:
        ticket = 0
        attempts = 0
        while ticket < ticket_count and attempts < _MAX_DEDUPE_ATTEMPTS:
            attempts += 1
            mains = _draw_main_set(
                rng, strategy, history, recommendations, ticket, weights_cache
            )
            powerball = _draw_powerball(
                rng, strategy, history, recommendations, weights_cache, source_index=ticket
            )
            key = (tuple(mains), powerball)
            if key in seen_full:
                continue
            seen_full.add(key)
            seen_mains.add(tuple(mains))
            games.append({"mains": mains, "powerball": powerball})
            ticket += 1
        if ticket < ticket_count:
            warnings.append(
                f"Only {ticket} distinct games could be generated from this source."
            )

    games_count = len(games)
    cost = round(games_count * GAME.price_per_game, 2)

    params = {
        "strategy": strategy,
        "bet_type": bet_type,
        "ticket_count": ticket_count,
        "main_pool": GAME.main_pool,
        "main_pick": GAME.main_pick,
        "powerball_pool": GAME.powerball_pool,
        "price_per_game": GAME.price_per_game,
        "frequency_smoothing": 1.0 if strategy == "historical_frequency" else None,
        "cutoff_draw": max((d["draw_number"] for d in history), default=None),
        "recommendation_sources": [r.get("source_slug") for r in recommendations],
        "generator_version": GENERATOR_VERSION,
        "prng_library": PRNG_LIBRARY,
    }
    if extra_params:
        params.update(extra_params)

    return GenerationResult(
        games=games,
        strategy=strategy,
        bet_type=bet_type,
        ticket_count=ticket_count,
        games_count=games_count,
        cost=cost,
        seed_text=seed_text,
        seed_int=seed_int,
        params=params,
        recommendations=list(recommendations),
        hist_snapshot=history_snapshot(history),
        hist_cutoff_draw=max((d["draw_number"] for d in history), default=None),
        hist_cutoff_hash=cutoff_hash(history) if history else None,
        warnings=warnings,
    )


def to_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


# --------------------------------------------------------------------------- #
# Manual entry parsing
# --------------------------------------------------------------------------- #
def parse_numbers(text: str, k: int = GAME.main_pick, pool: int = GAME.main_pool) -> list[int]:
    """Parse '1,5,9 12 33' style input into a validated, sorted number set."""
    raw = [p for p in text.replace(";", " ").replace("|", " ").replace(",", " ").split() if p]
    try:
        nums = sorted(int(p) for p in raw)
    except ValueError as exc:
        raise ValueError("numbers must be integers separated by spaces or commas") from exc
    if len(nums) != k:
        raise ValueError(f"expected exactly {k} numbers, got {len(nums)}")
    if len(set(nums)) != len(nums):
        raise ValueError("numbers must not repeat")
    if nums[0] < 1 or nums[-1] > pool:
        raise ValueError(f"numbers must be between 1 and {pool}")
    return nums
