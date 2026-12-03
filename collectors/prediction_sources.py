"""Prediction-source collection.

Compliance rules baked in:

* ``robots.txt`` is fetched once per host and checked before every request.
* One request per source per collection run, with a delay between requests to the
  same host.
* No login, no captcha solving, no header spoofing beyond a normal browser
  User-Agent, no attempt to defeat bot protection.
* Parsing is strict: if the published number set cannot be located with
  confidence, the source is recorded as failed.  We never invent a recommendation.

What these sites publish is a frequency-derived candidate list ("hot numbers"),
not a guaranteed ticket.  The extraction method is stored with every capture so a
reader can see exactly what was taken from the page.
"""

from __future__ import annotations

import json
import re
import time
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from config import (
    GAME,
    PREDICTION_SOURCES,
    REQUEST_DELAY,
    REQUEST_TIMEOUT,
    USER_AGENT,
)
from database import db

_ROBOTS_CACHE: dict[str, RobotFileParser | None] = {}
_LAST_REQUEST: dict[str, float] = {}


class SourceError(RuntimeError):
    """Fetch or parse failure for one prediction source."""


def source_config(slug: str) -> dict:
    for item in PREDICTION_SOURCES:
        if item["slug"] == slug:
            return item
    raise KeyError(slug)


# --------------------------------------------------------------------------- #
# Politeness
# --------------------------------------------------------------------------- #
def robots_allowed(url: str) -> tuple[bool, str]:
    """Check robots.txt with the generic ``*`` rules.  Fails open on 404."""
    host = urlparse(url).netloc
    if host not in _ROBOTS_CACHE:
        parser = RobotFileParser()
        parser.set_url(f"https://{host}/robots.txt")
        try:
            resp = requests.get(
                f"https://{host}/robots.txt",
                headers={"User-Agent": USER_AGENT},
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code == 200:
                parser.parse(resp.text.splitlines())
                _ROBOTS_CACHE[host] = parser
            else:
                _ROBOTS_CACHE[host] = None
        except requests.RequestException:
            _ROBOTS_CACHE[host] = None
    parser = _ROBOTS_CACHE[host]
    if parser is None:
        return True, "robots.txt unavailable or absent"
    allowed = parser.can_fetch("*", url)
    return allowed, "allowed by robots.txt" if allowed else "disallowed by robots.txt"


def _fetch(url: str) -> str:
    allowed, reason = robots_allowed(url)
    if not allowed:
        raise SourceError(f"not fetched: {reason}")
    host = urlparse(url).netloc
    last = _LAST_REQUEST.get(host)
    if last is not None:
        wait = REQUEST_DELAY - (time.time() - last)
        if wait > 0:
            time.sleep(wait)
    try:
        resp = requests.get(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "en-AU,en;q=0.9",
            },
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise SourceError(f"request failed: {exc}") from exc
    finally:
        _LAST_REQUEST[host] = time.time()
    if resp.status_code != 200:
        raise SourceError(f"HTTP {resp.status_code}")
    return resp.text


# --------------------------------------------------------------------------- #
# Parsers
# --------------------------------------------------------------------------- #
def _numbers_from(segment: str, limit: int = GAME.main_pick) -> list[int]:
    nums = [int(n) for n in re.findall(r"\b(\d{1,2})\b", segment)]
    valid = [n for n in nums if 1 <= n <= GAME.main_pool]
    deduped: list[int] = []
    for n in valid:
        if n not in deduped:
            deduped.append(n)
    return deduped[:limit]


def parse_lottodeamon(html: str) -> dict:
    text = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)
    match = re.search(r"Hot numbers are:?\s*([\d,\s]{10,120})", text, re.IGNORECASE)
    if not match:
        raise SourceError("hot-number sentence not found")
    numbers = _numbers_from(match.group(1), 10)
    if len(numbers) < GAME.main_pick:
        raise SourceError(f"only {len(numbers)} hot numbers parsed")
    return {
        "mains": sorted(numbers[: GAME.main_pick]),
        "powerball": None,
        "method": "top 7 of the site's published 'hot numbers' list",
        "excerpt": match.group(0)[:300],
    }


def parse_lottoster(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ", strip=True)
    match = re.search(
        r"most repeated numbers[^0-9]{0,160}((?:\d{1,2}\s*[\d.]+\s*%\s*){7,})",
        text,
        re.IGNORECASE,
    )
    if not match:
        match = re.search(r"((?:\b\d{1,2}\s+[\d.]{1,6}\s*%\s*){7,})", text)
    if not match:
        raise SourceError("percentage-weighted hot-number block not found")
    pairs = re.findall(r"\b(\d{1,2})\s+[\d.]{1,6}\s*%", match.group(1))
    numbers = [int(n) for n in pairs if 1 <= int(n) <= GAME.main_pool]
    if len(numbers) < GAME.main_pick:
        raise SourceError(f"only {len(numbers)} ranked numbers parsed")
    return {
        "mains": sorted(numbers[: GAME.main_pick]),
        "powerball": None,
        "method": "top 7 of the site's most-repeated numbers (last 25 draws)",
        "excerpt": match.group(0)[:300],
    }


def parse_smartlottos(html: str) -> dict:
    text = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)
    # The page has several "Hot Numbers" headings; only the canonical block that
    # is followed by the strategy explanation carries the actual number set.
    match = re.search(
        r"Hot Numbers\s+Drawn more often than chance predicts\s*((?:\b\d{1,2}\b\s*){7,10})",
        text,
        re.IGNORECASE,
    )
    if not match:
        match = re.search(
            r"Hot Numbers\s+Strategy[^0-9]{0,120}Regenerate\s*((?:\b\d{1,2}\b\s*){7,9})",
            text,
            re.IGNORECASE,
        )
    if not match:
        raise SourceError("hot-number block not found")
    numbers = _numbers_from(match.group(1), 12)
    if len(numbers) < GAME.main_pick:
        raise SourceError(f"only {len(numbers)} numbers parsed")
    return {
        "mains": sorted(numbers[: GAME.main_pick]),
        "powerball": None,
        "method": "top 7 of the site's published hot-number set",
        "excerpt": match.group(0)[:300],
    }


PARSERS = {
    "lottodeamon": parse_lottodeamon,
    "lottoster": parse_lottoster,
    "smartlottos": parse_smartlottos,
}


# --------------------------------------------------------------------------- #
# Collection
# --------------------------------------------------------------------------- #
def fetch_source(slug: str, draw_number: int | None = None) -> dict:
    cfg = source_config(slug)
    parser = PARSERS.get(slug)
    if parser is None:
        raise SourceError(f"no parser registered for {slug}")
    html = _fetch(cfg["url"])
    parsed = parser(html)
    return {
        "source_slug": slug,
        "source_name": cfg["name"],
        "url": cfg["url"],
        "draw_number": draw_number,
        "mains": parsed["mains"],
        "powerball": parsed.get("powerball"),
        "method": parsed["method"],
        "raw_excerpt": parsed.get("excerpt", "")[:500],
        "is_manual": 0,
        "fetched_at": db.utc_now(),
    }


def store_prediction(record: dict) -> bool:
    """Store a capture, skipping an identical one for the same source and draw."""
    latest = db.query_one(
        "SELECT mains_json, draw_number, powerball FROM predictions"
        " WHERE source_slug = ? ORDER BY fetched_at DESC, id DESC LIMIT 1",
        (record["source_slug"],),
    )
    if latest is not None:
        same_numbers = latest["mains_json"] == json.dumps(sorted(record["mains"]))
        same_draw = (latest["draw_number"] or None) == (record.get("draw_number") or None)
        if same_numbers and same_draw:
            return False
    db.execute(
        """INSERT INTO predictions (source_slug, source_name, url, draw_number, mains_json,
               powerball, method, raw_excerpt, is_manual, fetched_at, notes)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (
            record["source_slug"],
            record["source_name"],
            record.get("url"),
            record.get("draw_number"),
            json.dumps(sorted(record["mains"])),
            record.get("powerball"),
            record.get("method"),
            record.get("raw_excerpt"),
            int(record.get("is_manual", 0)),
            record.get("fetched_at") or db.utc_now(),
            record.get("notes"),
        ),
    )
    return True


def collect_all(draw_number: int | None = None, slugs: list[str] | None = None) -> list[dict]:
    options = slugs or [s["slug"] for s in PREDICTION_SOURCES]
    results = []
    for slug in options:
        try:
            record = fetch_source(slug, draw_number)
            stored = store_prediction(record)
            results.append(
                {
                    "slug": slug,
                    "name": record["source_name"],
                    "status": "stored" if stored else "unchanged",
                    "error": None,
                    "mains": record["mains"],
                }
            )
        except Exception as exc:  # noqa: BLE001 - reported verbatim to the user
            results.append({"slug": slug, "name": slug, "status": "error", "error": str(exc)})
            db.log_update("predictions", slug, "error", str(exc))

    stored_count = sum(1 for r in results if r["status"] == "stored")
    db.log_update(
        "predictions",
        "all",
        "ok" if stored_count else "error",
        f"{stored_count} of {len(results)} captures stored; "
        + "; ".join(f"{r['slug']}={r['status']}" for r in results),
        added=stored_count,
    )
    return results


def add_manual(
    source_name: str,
    mains: list[int],
    powerball: int | None = None,
    draw_number: int | None = None,
    notes: str | None = None,
) -> bool:
    if len(mains) != GAME.main_pick:
        raise ValueError(f"enter exactly {GAME.main_pick} main numbers")
    if len(set(mains)) != len(mains):
        raise ValueError("numbers must not repeat")
    if min(mains) < 1 or max(mains) > GAME.main_pool:
        raise ValueError(f"numbers must be between 1 and {GAME.main_pool}")
    if powerball is not None and not (1 <= powerball <= GAME.powerball_pool):
        raise ValueError(f"powerball must be between 1 and {GAME.powerball_pool}")
    record = {
        "source_slug": re.sub(r"[^a-z0-9]+", "_", source_name.lower()).strip("_") or "manual",
        "source_name": source_name,
        "url": None,
        "draw_number": draw_number,
        "mains": sorted(int(n) for n in mains),
        "powerball": powerball,
        "method": "manual entry",
        "raw_excerpt": None,
        "is_manual": 1,
        "fetched_at": db.utc_now(),
        "notes": notes,
    }
    ok = store_prediction(record)
    db.log_update("predictions", record["source_slug"], "ok", "manual recommendation recorded")
    return ok


# --------------------------------------------------------------------------- #
# Reading back
# --------------------------------------------------------------------------- #
def latest_recommendations(draw_number: int | None = None) -> list[dict]:
    """Most recent capture per source, optionally restricted to one target draw."""
    if draw_number is not None:
        rows = db.query(
            """SELECT p.* FROM predictions p
               JOIN (SELECT source_slug, MAX(fetched_at) AS ts FROM predictions
                     WHERE draw_number IS ? OR draw_number IS NULL
                     GROUP BY source_slug) lastest
                 ON p.source_slug = lastest.source_slug AND p.fetched_at = lastest.ts
               ORDER BY p.source_name""",
            (draw_number,),
        )
    else:
        rows = db.query(
            """SELECT p.* FROM predictions p
               JOIN (SELECT source_slug, MAX(fetched_at) AS ts FROM predictions
                     GROUP BY source_slug) lastest
                 ON p.source_slug = lastest.source_slug AND p.fetched_at = lastest.ts
               ORDER BY p.source_name"""
        )
    out = []
    for row in rows.to_dict("records"):
        out.append(
            {
                "id": row["id"],
                "source_slug": row["source_slug"],
                "source_name": row["source_name"],
                "url": row["url"],
                "draw_number": row["draw_number"],
                "mains": json.loads(row["mains_json"]),
                "powerball": row["powerball"],
                "method": row["method"],
                "fetched_at": row["fetched_at"],
                "is_manual": row["is_manual"],
                "raw_excerpt": row["raw_excerpt"],
            }
        )
    return out


def recommendations_by_draw() -> dict[int, list[dict]]:
    """All captures grouped by target draw (used by the backtester)."""
    rows = db.query(
        "SELECT * FROM predictions WHERE draw_number IS NOT NULL ORDER BY fetched_at"
    )
    grouped: dict[int, list[dict]] = {}
    for row in rows.to_dict("records"):
        grouped.setdefault(int(row["draw_number"]), []).append(
            {
                "source_slug": row["source_slug"],
                "source_name": row["source_name"],
                "url": row["url"],
                "mains": json.loads(row["mains_json"]),
                "powerball": row["powerball"],
                "fetched_at": row["fetched_at"],
                "method": row["method"],
            }
        )
    return grouped
