"""Experiment lifecycle: create (immutable), settle against a real draw, report.

A generated ticket set is written once, before the target draw.  Settlement goes
into a separate table so the original record can never be rewritten -- the
database triggers enforce this, it is not only a UI convention.
"""

from __future__ import annotations

import json
import math
import secrets
from datetime import date, timedelta

import pandas as pd

from config import GAME, STRATEGIES
from database import db
from engine.matching import dividend_map, evaluate_games, prize_map
from engine.probability import ProbabilityEngine


def new_experiment_id(when: date | None = None) -> str:
    day = (when or date.today()).strftime("%Y%m%d")
    return f"EXP-{day}-{secrets.token_hex(3).upper()}"


def target_draw_guess(last_draw_number: int | None) -> int:
    return int(last_draw_number) + 1 if last_draw_number else 1


def save_experiment(result, target_draw_number: int, target_draw_date: str,
                    notes: str | None = None) -> str:
    """Persist a generation. Raises if nothing distinct was generated."""
    if not result.games:
        raise ValueError("nothing to save: no distinct games were generated")

    experiment_id = new_experiment_id()
    db.execute(
        """INSERT INTO experiments (experiment_id, created_at, target_draw_number,
               target_draw_date, strategy, bet_type, ticket_count, games_count, cost,
               seed, seed_int, prng, algorithm, algorithm_version, hist_cutoff_draw,
               hist_cutoff_hash, params_json, recommendations_json, hist_snapshot_json,
               numbers_json, status, notes)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            experiment_id,
            result.created_at,
            int(target_draw_number),
            target_draw_date,
            result.strategy,
            result.bet_type,
            result.ticket_count,
            result.games_count,
            result.cost,
            result.seed_text,
            str(result.seed_int),
            result.prng,
            result.algorithm,
            result.algorithm_version,
            result.hist_cutoff_draw,
            result.hist_cutoff_hash,
            json.dumps(result.params, sort_keys=True),
            json.dumps(result.recommendations, sort_keys=True),
            json.dumps(result.hist_snapshot, sort_keys=True),
            json.dumps(result.games, sort_keys=True),
            "open",
            notes,
        ),
    )
    db.log_update(
        "manual", "experiment", "ok",
        f"{experiment_id} saved for draw {target_draw_number} ({result.games_count} games)",
    )
    return experiment_id


# --------------------------------------------------------------------------- #
# Settlement
# --------------------------------------------------------------------------- #
def settle_experiment(experiment_id: str, draw_row=None) -> dict | None:
    row = db.query_one("SELECT * FROM experiments WHERE experiment_id = ?", (experiment_id,))
    if row is None:
        raise ValueError(f"unknown experiment {experiment_id}")
    if draw_row is None:
        draw_row = db.query_one(
            "SELECT * FROM draws WHERE draw_number = ?", (row["target_draw_number"],)
        )
    if draw_row is None:
        return None

    games = json.loads(row["numbers_json"])
    draw = {
        "draw_number": draw_row["draw_number"],
        "draw_date": draw_row["draw_date"],
        "mains": json.loads(draw_row["mains_json"]),
        "powerball": draw_row["powerball"],
    }
    scored = evaluate_games(
        games, draw, prize_map(draw_row), dividends=dividend_map(draw_row)
    )
    net = scored["prize_total"] - float(row["cost"])

    db.execute(
        """INSERT INTO experiment_results (experiment_id, draw_number, settled_at,
               best_matches, best_powerball, best_ticket_index, best_division, cost,
               prize_total, net_profit, division_counts_json, detail_json)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(experiment_id) DO UPDATE SET
               draw_number = excluded.draw_number, settled_at = excluded.settled_at,
               best_matches = excluded.best_matches,
               best_powerball = excluded.best_powerball,
               best_ticket_index = excluded.best_ticket_index,
               best_division = excluded.best_division,
               cost = excluded.cost, prize_total = excluded.prize_total,
               net_profit = excluded.net_profit,
               division_counts_json = excluded.division_counts_json,
               detail_json = excluded.detail_json""",
        (
            experiment_id,
            draw["draw_number"],
            db.utc_now(),
            scored["best_matches"],
            scored["best_powerball"],
            scored["best_ticket_index"],
            scored["best_division"],
            float(row["cost"]),
            scored["prize_total"],
            net,
            json.dumps(scored["division_counts"]),
            json.dumps(scored["tickets"]),
        ),
    )
    db.execute("UPDATE experiments SET status = 'settled' WHERE experiment_id = ?", (experiment_id,))
    return scored


def settle_all_pending() -> list[dict]:
    """Settle every open experiment whose target draw has been recorded."""
    pending = db.query(
        """SELECT e.experiment_id, e.target_draw_number FROM experiments e
           LEFT JOIN experiment_results r ON r.experiment_id = e.experiment_id
           JOIN draws d ON d.draw_number = e.target_draw_number
           WHERE r.experiment_id IS NULL"""
    )
    settled = []
    for row in pending.to_dict("records"):
        try:
            scored = settle_experiment(row["experiment_id"])
            if scored:
                settled.append(
                    {
                        "experiment_id": row["experiment_id"],
                        "draw_number": row["target_draw_number"],
                        "best_matches": scored["best_matches"],
                        "prize": scored["prize_total"],
                    }
                )
        except Exception as exc:  # noqa: BLE001
            db.log_update("manual", "settle", "error", f"{row['experiment_id']}: {exc}")
    return settled


# --------------------------------------------------------------------------- #
# Reading
# --------------------------------------------------------------------------- #
def experiments_frame(limit: int | None = None, strategy: str | None = None) -> pd.DataFrame:
    sql = """
        SELECT e.experiment_id, e.created_at, e.target_draw_number, e.target_draw_date,
               e.strategy, e.bet_type, e.ticket_count, e.games_count, e.cost, e.seed,
               e.algorithm, e.algorithm_version, e.hist_cutoff_draw, e.status,
               r.best_matches, r.best_powerball, r.best_division, r.prize_total,
               r.net_profit, r.settled_at
        FROM experiments e
        LEFT JOIN experiment_results r ON r.experiment_id = e.experiment_id
        {where}
        ORDER BY e.created_at DESC, e.experiment_id DESC
        {limit}
    """
    params: list = []
    where = ""
    if strategy:
        where = "WHERE e.strategy = ?"
        params.append(strategy)
    limit_sql = ""
    if limit:
        limit_sql = f"LIMIT {int(limit)}"
    df = db.query(sql.format(where=where, limit=limit_sql), params)
    if not df.empty:
        df["strategy_label"] = df["strategy"].map(
            lambda s: STRATEGIES.get(s, {}).get("label", s)
        )
    return df


def experiment_detail(experiment_id: str) -> dict | None:
    row = db.query_one("SELECT * FROM experiments WHERE experiment_id = ?", (experiment_id,))
    if row is None:
        return None
    detail = dict(row)
    for key in ("params_json", "recommendations_json", "hist_snapshot_json", "numbers_json"):
        try:
            detail[key.replace("_json", "")] = json.loads(row[key]) if row[key] else None
        except (TypeError, ValueError):
            detail[key.replace("_json", "")] = None
    result = db.query_one(
        "SELECT * FROM experiment_results WHERE experiment_id = ?", (experiment_id,)
    )
    detail["result"] = dict(result) if result else None
    if result and result["detail_json"]:
        detail["result"]["tickets"] = json.loads(result["detail_json"])
    if result and result["division_counts_json"]:
        detail["result"]["division_counts"] = json.loads(result["division_counts_json"])
    return detail


def _wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    phat = successes / n
    denom = 1 + z * z / n
    centre = (phat + z * z / (2 * n)) / denom
    margin = z * math.sqrt(phat * (1 - phat) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - margin), min(1.0, centre + margin)


def strategy_stats() -> pd.DataFrame:
    """Long-run performance per strategy, with sample size and a win-rate interval."""
    df = db.query(
        """SELECT e.strategy, e.bet_type, e.cost, e.ticket_count,
                  r.prize_total, r.net_profit, r.best_matches, r.best_powerball
           FROM experiments e
           JOIN experiment_results r ON r.experiment_id = e.experiment_id"""
    )
    if df.empty:
        return df
    rows = []
    for (strategy, bet_type), group in df.groupby(["strategy", "bet_type"]):
        n = len(group)
        wins = int((group["prize_total"] > 0).sum())
        cost = float(group["cost"].sum())
        returns = float(group["prize_total"].sum())
        lo, hi = _wilson_interval(wins, n)
        rows.append(
            {
                "strategy": strategy,
                "strategy_label": STRATEGIES.get(strategy, {}).get("label", strategy),
                "bet_type": bet_type,
                "experiments": n,
                "draws": int(group.shape[0]),
                "tickets": int(group["ticket_count"].sum()),
                "cost": round(cost, 2),
                "returns": round(returns, 2),
                "net": round(returns - cost, 2),
                "roi": (returns - cost) / cost if cost else 0.0,
                "mean_best_matches": float(group["best_matches"].mean()),
                "powerball_hit_rate": float(group["best_powerball"].mean()),
                "any_prize_rate": wins / n if n else 0.0,
                "any_prize_ci_low": lo,
                "any_prize_ci_high": hi,
                "sample_warning": "very small sample" if n < 30 else "",
            }
        )
    out = pd.DataFrame(rows)
    return out.sort_values(["bet_type", "strategy_label"]).reset_index(drop=True)


def seed_stats() -> pd.DataFrame:
    """Performance grouped by the seed used, for reproducibility auditing."""
    df = db.query(
        """SELECT e.seed, e.strategy, e.created_at, e.ticket_count, e.cost,
                  r.prize_total, r.best_matches
           FROM experiments e
           JOIN experiment_results r ON r.experiment_id = e.experiment_id
           ORDER BY e.seed"""
    )
    if df.empty:
        return df
    grouped = (
        df.groupby(["seed", "strategy"])
        .agg(
            experiments=("seed", "size"),
            cost=("cost", "sum"),
            returns=("prize_total", "sum"),
            mean_matches=("best_matches", "mean"),
        )
        .reset_index()
    )
    grouped["net"] = grouped["returns"] - grouped["cost"]
    grouped["roi"] = grouped.apply(
        lambda r: (r["returns"] - r["cost"]) / r["cost"] if r["cost"] else 0.0, axis=1
    )
    return grouped.sort_values(["seed", "strategy"]).reset_index(drop=True)


def lifetime_totals() -> dict:
    row = db.query_one(
        """SELECT COUNT(*) AS experiments, COALESCE(SUM(e.cost), 0) AS cost,
                  COALESCE(SUM(r.prize_total), 0) AS returns,
                  COALESCE(SUM(r.net_profit), 0) AS net
           FROM experiments e
           LEFT JOIN experiment_results r ON r.experiment_id = e.experiment_id"""
    )
    total_games = db.query_one("SELECT COALESCE(SUM(games_count), 0) AS games FROM experiments")
    cost = float(row["cost"] or 0.0)
    returns = float(row["returns"] or 0.0)
    return {
        "experiments": int(row["experiments"] or 0),
        "games": int(total_games["games"] or 0),
        "cost": cost,
        "returns": returns,
        "net": returns - cost,
        "roi": (returns - cost) / cost if cost else 0.0,
    }


def naive_benchmark_roi() -> float:
    """What a ticket set returns on average under exact probabilities.

    Uses the most recent observed dividends as the prize model, so it is the
    honest 'expected' comparator for a real experiment record.
    """
    from engine.expected_value import ExpectedValueEngine

    latest = db.query_one("SELECT * FROM draws ORDER BY draw_number DESC LIMIT 1")
    observed: dict[int, float] = {}
    jackpot = None
    if latest is not None:
        observed = prize_map(latest)
        jackpot = observed.get(1)
    engine = ExpectedValueEngine()
    result = engine.standard_ev(
        1,
        jackpot=jackpot or 20_000_000.0,
        observed=observed,
        dividends=dividend_map(latest) if latest is not None else None,
    )
    return result.roi
