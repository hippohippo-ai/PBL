"""Orchestration of data refreshes and the small derived values the UI needs."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

import pandas as pd

from collectors import official_results as official
from collectors import prediction_sources as predictions
from database import db
from engine.matching import prize_map


def last_update(kind: str | None = None) -> dict | None:
    if kind:
        row = db.query_one(
            "SELECT * FROM data_updates WHERE kind = ? ORDER BY id DESC LIMIT 1", (kind,)
        )
    else:
        row = db.query_one("SELECT * FROM data_updates ORDER BY id DESC LIMIT 1")
    return dict(row) if row else None


def draws_frame() -> pd.DataFrame:
    df = db.query("SELECT * FROM draws ORDER BY draw_number DESC")
    if df.empty:
        return df
    df["mains"] = df["mains_json"].map(json.loads)
    return df


def draw_history_dicts() -> list[dict]:
    """Ascending list of draws in the shape the engine expects."""
    rows = db.query("SELECT draw_number, draw_date, mains_json, powerball, dividends_json,"
                    " jackpot_advertised FROM draws ORDER BY draw_number ASC")
    out = []
    for row in rows.to_dict("records"):
        out.append(
            {
                "draw_number": int(row["draw_number"]),
                "draw_date": row["draw_date"],
                "mains": json.loads(row["mains_json"]),
                "powerball": int(row["powerball"]),
                "dividends_json": row["dividends_json"],
                "jackpot_advertised": row["jackpot_advertised"],
            }
        )
    return out


def latest_draw() -> dict | None:
    row = db.query_one("SELECT * FROM draws ORDER BY draw_number DESC LIMIT 1")
    if row is None:
        return None
    data = dict(row)
    data["mains"] = json.loads(row["mains_json"])
    return data


def previous_draw(draw_number: int) -> dict | None:
    row = db.query_one(
        "SELECT * FROM draws WHERE draw_number < ? ORDER BY draw_number DESC LIMIT 1",
        (draw_number,),
    )
    if row is None:
        return None
    data = dict(row)
    data["mains"] = json.loads(row["mains_json"])
    return data


def refresh_predictions(draw_number: int | None = None) -> list[dict]:
    """Collect every configured prediction source once."""
    target = draw_number
    if target is None:
        latest = latest_draw()
        target = official.next_draw_number(latest["draw_number"] if latest else None)
    return predictions.collect_all(target)


def refresh_draws(max_draws: int = 10) -> dict:
    try:
        result = official.update_draws(max_draws=max_draws)
    except Exception as exc:  # noqa: BLE001 - reported, not hidden
        db.log_update("draws", "all", "error", f"update failed: {exc}")
        return {"error": str(exc), "added": 0, "updated": 0, "skipped": 0}
    from services import experiment_tracker

    settled = experiment_tracker.settle_all_pending()
    result["settled"] = settled
    return result


def update_status() -> pd.DataFrame:
    return db.query("SELECT * FROM data_updates ORDER BY id DESC LIMIT 25")


def auto_update_due(hours: int = 6) -> bool:
    """True when the last successful draw refresh is older than ``hours``."""
    row = db.query_one(
        "SELECT ts FROM data_updates WHERE kind = 'draws' AND status IN ('ok','skipped')"
        " ORDER BY id DESC LIMIT 1"
    )
    if row is None:
        return True
    try:
        last = datetime.strptime(row["ts"], "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return True
    return datetime.now(timezone.utc) - last.replace(tzinfo=timezone.utc) > timedelta(hours=hours)


# --------------------------------------------------------------------------- #
# CSV import / export
# --------------------------------------------------------------------------- #
def export_draws_csv(path) -> int:
    df = draws_frame()
    if df.empty:
        return 0
    cols = [
        "draw_number", "draw_date", "mains_json", "powerball", "jackpot_advertised",
        "div1_prize", "source", "fetched_at", "is_manual",
    ]
    out = df[cols].copy()
    out["mains"] = out["mains_json"].map(lambda v: " ".join(f"{n:02d}" for n in json.loads(v)))
    out = out.drop(columns=["mains_json"]).rename(columns={"mains": "numbers"})
    out.to_csv(path, index=False)
    return len(out)


def import_draws_csv(path) -> dict:
    """Import draws from CSV. Existing rows are left untouched unless corrected.

    Expected columns: draw_number, draw_date, numbers, powerball, plus optional
    jackpot_advertised / div1_prize.
    """
    df = pd.read_csv(path)
    required = {"draw_number", "draw_date", "numbers", "powerball"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"missing required columns: {', '.join(sorted(missing))}")

    added = skipped = errors = 0
    for row in df.to_dict("records"):
        try:
            mains = sorted(int(n) for n in str(row["numbers"]).replace(",", " ").split())
            powerball = int(row["powerball"])
            problems = official.validate_draw(mains, powerball)
            if problems:
                raise ValueError("; ".join(problems))
            exists = db.query_one(
                "SELECT draw_number FROM draws WHERE draw_number = ?", (int(row["draw_number"]),)
            )
            if exists:
                skipped += 1
                continue
            record = {
                "draw_number": int(row["draw_number"]),
                "draw_date": str(row["draw_date"])[:10],
                "mains": mains,
                "powerball": powerball,
                "jackpot_advertised": float(row.get("jackpot_advertised") or 0) or None,
                "dividends": [],
                "source": "CSV import",
                "source_url": None,
                "fetched_at": db.utc_now(),
                "is_manual": 1,
            }
            inserted, _ = official.store_draw(record, fetch_dividends=False)
            added += int(inserted)
        except Exception:  # noqa: BLE001 - counted, not swallowed silently
            errors += 1
    db.log_update("draws", "csv", "ok" if added else "skipped",
                  f"imported {added} draws, {skipped} already present, {errors} rejected",
                  added=added, skipped=skipped)
    return {"added": added, "skipped": skipped, "errors": errors}


# --------------------------------------------------------------------------- #
# Dashboard context
# --------------------------------------------------------------------------- #
def next_jackpot(max_age_hours: float = 6.0) -> dict | None:
    """Cached advertised jackpot for the upcoming draw, or None if unavailable.

    The cache is shared with the dashboard. Callers that only need a modelling
    default should still treat a ``None`` result as "unavailable" rather than
    inventing an amount.
    """
    cached = db.get_setting("next_jackpot_json")
    cached_ts = db.get_setting("next_jackpot_ts")
    if cached and cached_ts:
        try:
            age = datetime.now(timezone.utc) - datetime.strptime(
                cached_ts, "%Y-%m-%dT%H:%M:%SZ"
            ).replace(tzinfo=timezone.utc)
            if age < timedelta(hours=max_age_hours):
                parsed = json.loads(cached)
                if isinstance(parsed, dict):
                    return parsed
        except (ValueError, json.JSONDecodeError):
            pass

    info = official.fetch_next_jackpot()
    if info:
        db.set_setting("next_jackpot_json", json.dumps(info))
        db.set_setting("next_jackpot_ts", db.utc_now())
    return info


def dashboard_context() -> dict:
    latest = latest_draw()
    next_date = official.next_draw_date(latest["draw_date"] if latest else None)
    next_number = official.next_draw_number(latest["draw_number"] if latest else None)

    return {
        "latest": latest,
        "next_draw_number": next_number,
        "next_draw_date": next_date,
        "jackpot": next_jackpot(),
    }


__all__ = [
    "draws_frame",
    "draw_history_dicts",
    "latest_draw",
    "previous_draw",
    "refresh_draws",
    "refresh_predictions",
    "update_status",
    "auto_update_due",
    "export_draws_csv",
    "import_draws_csv",
    "next_jackpot",
    "dashboard_context",
    "prize_map",
]
