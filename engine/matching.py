"""Ticket-vs-draw matching.

Single source of truth for "how many did this ticket match", "which division
does that pay" and how observed dividend metadata becomes a per-winner amount.
Used by the experiment tracker, the backtester and the tests.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from config import GAME, GameConfig


def division_for(matches: int, powerball_matched: bool, game: GameConfig = GAME) -> int | None:
    """Division number for a match pattern, or None when the ticket wins nothing."""
    for rule in game.divisions:
        if rule.mains_matched == matches and rule.powerball_matched == powerball_matched:
            return rule.division
    return None


def division_label(division: int | None, game: GameConfig = GAME) -> str:
    if not division:
        return "No prize"
    for rule in game.divisions:
        if rule.division == division:
            return f"Div {rule.division} ({rule.label})"
    return f"Div {division}"


def draw_from_row(row) -> dict:
    """Normalise a DB row / mapping into the dict shape used across the engine."""
    mains = row["mains_json"] if isinstance(row, dict) and "mains_json" in row else None
    if mains is not None:
        import json

        mains = json.loads(mains)
    else:
        mains = row.get("mains", [])
    return {
        "draw_number": int(row["draw_number"]),
        "draw_date": row["draw_date"],
        "mains": sorted(int(n) for n in mains),
        "powerball": int(row["powerball"]),
    }


def _field(row, key, default=None):
    """Read a field from a dict or sqlite3.Row, tolerating a missing key."""
    try:
        value = row[key]
    except (KeyError, IndexError, TypeError):
        return default
    return default if value is None else value


def _as_float(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0.0 else None


def _as_int(value) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class Dividend:
    """One division's observed prize breakdown.

    ``prize`` is the published per-winner amount, ``pool`` the total paid in the
    division and ``winners`` the number of winning entries. Any field the source
    omitted is ``None``; callers must fall back to a flat prize rather than
    invent a number.
    """

    division: int
    prize: float | None = None
    winners: int | None = None
    pool: float | None = None

    @property
    def observed_winners(self) -> int | None:
        if self.winners is None or self.winners < 0:
            return None
        return int(self.winners)

    @property
    def pool_amount(self) -> float | None:
        if self.pool is not None and self.pool > 0:
            return float(self.pool)
        if (
            self.prize is not None
            and self.prize > 0
            and self.observed_winners is not None
            and self.observed_winners > 0
        ):
            return float(self.prize) * self.observed_winners
        return None

    @property
    def can_dilute(self) -> bool:
        return (
            self.observed_winners is not None
            and self.observed_winners > 0
            and (self.pool_amount or 0.0) > 0.0
        )

    def diluted_prize(
        self, own_winners: float | int, fallback: float | None = None
    ) -> float | None:
        """Per-winner amount after adding ``own_winners`` to the observed count."""
        if not self.can_dilute:
            return fallback if fallback is not None else self.prize
        own = max(float(own_winners), 0.0)
        if own <= 0:
            return (
                float(self.prize)
                if self.prize is not None and self.prize > 0
                else self.pool_amount / self.observed_winners
            )
        return self.pool_amount / (self.observed_winners + own)


def dividend_map(draw_row) -> dict[int, Dividend]:
    """Observed per-division dividend metadata, tolerant of missing fields."""
    import json

    try:
        raw = _field(draw_row, "dividends_json")
        dividends = raw if isinstance(raw, list) else (json.loads(raw) if raw else [])
    except (TypeError, ValueError):
        dividends = []
    out: dict[int, Dividend] = {}
    for entry in dividends:
        if not isinstance(entry, dict):
            continue
        try:
            division = int(entry.get("division"))
        except (TypeError, ValueError):
            continue
        prize = _as_float(entry.get("prize"))
        winners = _as_int(entry.get("winners"))
        pool = _as_float(entry.get("pool"))
        if prize is None and winners is None and pool is None:
            continue
        out[division] = Dividend(division, prize, winners, pool)
    return out


def prize_map(draw_row) -> dict[int, float]:
    """Per-division per-winner amount from a stored draw."""
    prizes: dict[int, float] = {
        division: dividend.prize
        for division, dividend in dividend_map(draw_row).items()
        if dividend.prize is not None
    }

    # Division 1 is worth the advertised jackpot to a sole winner when the draw
    # recorded no paid Division 1 (jackpot rolled over and this ticket would have
    # been the only winner).  The original amount stays untouched in the database.
    if not prizes.get(1):
        advertised = _field(draw_row, "jackpot_advertised")
        if advertised:
            prizes[1] = float(advertised)
    return prizes


def evaluate_games(
    games: Iterable[dict],
    draw: dict,
    prizes: dict[int, float] | None = None,
    game: GameConfig = GAME,
    dividends: dict[int, Dividend] | None = None,
) -> dict:
    """Score every ticket in a generation against one draw.

    When ``dividends`` carries observed winner counts and pools, the per-winner
    amount in a division is diluted by the winning games in this ticket set. A
    division without usable metadata keeps the flat ``prizes`` amount.
    """
    winning_mains = set(int(n) for n in draw["mains"])
    winning_pb = int(draw["powerball"])
    prizes = {int(k): float(v) for k, v in (prizes or {}).items()}

    tickets = []
    classified: list[dict] = []
    division_counts: dict[int, int] = {}

    for index, ticket in enumerate(games):
        mains = [int(n) for n in ticket["mains"]]
        matches = len(winning_mains & set(mains))
        pb_hit = int(ticket["powerball"]) == winning_pb
        division = division_for(matches, pb_hit, game)
        if division:
            division_counts[division] = division_counts.get(division, 0) + 1

        record = {
            "ticket": index + 1,
            "mains": mains,
            "powerball": int(ticket["powerball"]),
            "matches": matches,
            "powerball_matched": pb_hit,
            "division": division,
            "division_label": division_label(division, game),
            "prize": 0.0,
        }
        if ticket.get("entry_index") is not None:
            record["entry_index"] = int(ticket["entry_index"])
        classified.append(record)

    effective_prizes = dict(prizes)
    dilution: dict[int, dict] = {}
    for division, own_winners in division_counts.items():
        dividend = (dividends or {}).get(int(division))
        if dividend is None or not dividend.can_dilute:
            continue
        adjusted = dividend.diluted_prize(
            own_winners, fallback=prizes.get(int(division), 0.0)
        )
        if adjusted is None:
            continue
        effective_prizes[int(division)] = float(adjusted)
        dilution[int(division)] = {
            "observed_winners": dividend.observed_winners,
            "own_winners": int(own_winners),
            "pool": dividend.pool_amount,
            "prize": float(adjusted),
        }

    total_return = 0.0
    best = None
    for record in classified:
        division = record["division"]
        prize = float(effective_prizes.get(division, 0.0)) if division else 0.0
        record["prize"] = prize
        total_return += prize
        rank = (prize, record["matches"], int(record["powerball_matched"]))
        if best is None or rank > best[0]:
            best = (rank, record)
        tickets.append(record)

    best_record = best[1] if best else None
    return {
        "draw_number": int(draw["draw_number"]),
        "tickets": tickets,
        "prize_total": total_return,
        "division_counts": division_counts,
        "effective_prizes": effective_prizes,
        "dividend_dilution": dilution,
        "best": best_record,
        "best_matches": best_record["matches"] if best_record else 0,
        "best_powerball": int(best_record["powerball_matched"]) if best_record else 0,
        "best_division": best_record["division"] if best_record else None,
        "best_ticket_index": (best_record["ticket"] - 1) if best_record else None,
    }
