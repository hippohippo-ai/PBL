"""Official draw-result collection.

Source order
------------
1. The Lott JSON API (``data.api.thelott.com``) -- the official product feed.
   It sits behind a bot-protection layer and frequently answers 403 to plain
   clients.  We attempt it first because it is authoritative, but a rejection is
   recorded and never worked around.
2. The Lott public results page -- official HTML, parsed best-effort.
3. Australia National-Lottery results + dividends pages -- an independent mirror
   that publishes the same draws including per-division dividends.

Nothing is ever written when a fetch or parse fails, so a network problem can
never overwrite good data.  Every stored draw keeps its source, URL and fetch
time.
"""

from __future__ import annotations

import json
import re
import time
from datetime import date, datetime, timedelta

import requests
from bs4 import BeautifulSoup

from config import GAME, REQUEST_TIMEOUT, USER_AGENT
from database import db
from engine.generator import cutoff_hash  # noqa: F401  (re-exported for callers)

THE_LOTT_API = "https://data.api.thelott.com/sales/vmax/web/data/lotto/latestresults"
THE_LOTT_RESULTS = "https://www.thelott.com/powerball/results"
NLC_RESULTS = "https://australia.national-lottery.com/powerball/results"
# Zero-padded day and month: "05-11-2026" resolves, "5-11-2026" is a 404.
NLC_DIVIDENDS = "https://australia.national-lottery.com/powerball/results/{d:02d}-{m:02d}-{y}"
NLC_GAME = "https://australia.national-lottery.com/powerball"
LOTTO_NET_GAME = "https://www.lotto.net/australia-powerball"

_LAST_REQUEST: dict[str, float] = {}


class CollectionError(RuntimeError):
    """Raised when a source cannot be read or parsed.  Never silently ignored."""


def _throttle(url: str, delay: float) -> None:
    host = url.split("/")[2]
    last = _LAST_REQUEST.get(host)
    if last is not None:
        wait = delay - (time.time() - last)
        if wait > 0:
            time.sleep(wait)
    _LAST_REQUEST[host] = time.time()


def _get(url: str, delay: float = 1.5) -> str:
    _throttle(url, delay)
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
        raise CollectionError(f"request failed: {exc}") from exc
    if resp.status_code != 200:
        raise CollectionError(f"HTTP {resp.status_code} from {url}")
    return resp.text


def _post_json(url: str, payload) -> dict:
    _throttle(url, 3.0)
    try:
        resp = requests.post(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Content-Type": "application/json",
                "Accept": "application/json, text/plain, */*",
                "Origin": "https://www.thelott.com",
                "Referer": "https://www.thelott.com/",
            },
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise CollectionError(f"request failed: {exc}") from exc
    if resp.status_code != 200:
        raise CollectionError(f"HTTP {resp.status_code} from The Lott API")
    try:
        return resp.json()
    except ValueError as exc:
        raise CollectionError("The Lott API returned non-JSON content") from exc


# --------------------------------------------------------------------------- #
# Parsing helpers
# --------------------------------------------------------------------------- #
_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}
_MONTH_RE = "(" + "|".join(_MONTHS) + ")"


def parse_long_date(text: str, default_year: int | None = None) -> date | None:
    """'Thursday 26 November 2026' or 'Thursday 19 November' -> date."""
    m = re.search(rf"(\d{{1,2}})\s+{_MONTH_RE}(?:\s+(\d{{4}}))?", text, re.IGNORECASE)
    if not m:
        return None
    day = int(m.group(1))
    month = _MONTHS[m.group(2).lower()]
    year = int(m.group(3)) if m.group(3) else default_year
    if year is None:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _money(text: str) -> float | None:
    """First money-like figure in the text.

    Must match a whole number, not every digit in the string: a cell such as
    "$0.00 Jackpotted to Draw 1594" would otherwise read as 0.001594.
    """
    if not text:
        return None
    match = re.search(r"(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)", text)
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", ""))
    except ValueError:
        return None


def _clean_numbers(values) -> list[int]:
    nums = sorted(int(v) for v in values)
    return nums


def validate_draw(mains: list[int], powerball: int) -> list[str]:
    """Integrity checks applied before anything is stored."""
    problems: list[str] = []
    if len(mains) != GAME.main_pick:
        problems.append(f"expected {GAME.main_pick} main numbers, got {len(mains)}")
    if len(set(mains)) != len(mains):
        problems.append("duplicate main numbers")
    if mains and (min(mains) < 1 or max(mains) > GAME.main_pool):
        problems.append(f"main numbers outside 1-{GAME.main_pool}")
    if not (1 <= int(powerball) <= GAME.powerball_pool):
        problems.append(f"powerball outside 1-{GAME.powerball_pool}")
    return problems


# --------------------------------------------------------------------------- #
# Source 1: The Lott JSON API
# --------------------------------------------------------------------------- #
def fetch_the_lott_api(company_id: str = "Tattersalls") -> dict:
    payload = [{"CompanyId": company_id, "MaxDrawCount": 1, "OptionalProductFilter": ["Powerball"]}]
    data = _post_json(THE_LOTT_API, payload)
    results = data.get("DrawResults") or []
    if not results:
        raise CollectionError("The Lott API returned no Powerball draw")

    found = None
    for item in results:
        if str(item.get("ProductId", "")).lower() == "powerball":
            found = item
            break
    if found is None:
        raise CollectionError("The Lott API response contained no Powerball product")

    mains = _clean_numbers(found.get("PrimaryNumbers", []))
    secondary = found.get("SecondaryNumbers") or []
    if not secondary:
        raise CollectionError("The Lott API response had no Powerball number")
    powerball = int(secondary[0])
    problems = validate_draw(mains, powerball)
    if problems:
        raise CollectionError("invalid draw from The Lott API: " + "; ".join(problems))

    dividends = []
    for item in found.get("Dividends") or []:
        try:
            dividends.append(
                {
                    "division": int(item.get("Division")),
                    "prize": float(item.get("Dividend") or 0.0),
                    "winners": int(item.get("WinningEntries") or 0),
                    "pool": float(item.get("Dividend") or 0.0)
                    * int(item.get("WinningEntries") or 0),
                }
            )
        except (TypeError, ValueError):
            continue

    draw_date = str(found.get("DrawDate", ""))[:10]
    return {
        "draw_number": int(found["DrawNumber"]),
        "draw_date": draw_date,
        "mains": mains,
        "powerball": powerball,
        "jackpot_advertised": float(found.get("Div1Amount") or 0.0) or None,
        "dividends": sorted(dividends, key=lambda d: d["division"]),
        "source": "The Lott (official API)",
        "source_url": THE_LOTT_API,
        "fetched_at": db.utc_now(),
        "is_manual": 0,
    }


# --------------------------------------------------------------------------- #
# Source 2: The Lott public results page
# --------------------------------------------------------------------------- #
def fetch_the_lott_html() -> dict:
    html = _get(THE_LOTT_RESULTS)
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ", strip=True)

    draw_match = re.search(r"Draw\s+(\d{3,5})", text)
    if not draw_match:
        raise CollectionError("could not locate a draw number on The Lott results page")
    draw_number = int(draw_match.group(1))

    date_match = re.search(r"\d{1,2}\s+" + _MONTH_RE + r"\s+\d{4}", text)
    draw_date = parse_long_date(date_match.group(0)) if date_match else None
    if draw_date is None:
        raise CollectionError("could not locate a draw date on The Lott results page")

    balls = []
    for node in soup.select("[class*=ball]"):
        label = node.get_text(strip=True)
        if re.fullmatch(r"\d{1,2}", label):
            classes = " ".join(node.get("class", []))
            balls.append((int(label), "powerball" in classes.lower()))
    mains = sorted(n for n, is_pb in balls if not is_pb)
    pbs = [n for n, is_pb in balls if is_pb]
    if not pbs:
        raise CollectionError("could not separate the Powerball on The Lott results page")
    powerball = pbs[-1]
    problems = validate_draw(mains, powerball)
    if problems:
        raise CollectionError("invalid draw parsed from The Lott page: " + "; ".join(problems))

    jackpot = None
    jackpot_match = re.search(r"Jackpot[^$]{0,40}\$([\d,]+)", text)
    if jackpot_match:
        jackpot = _money(jackpot_match.group(1))

    return {
        "draw_number": draw_number,
        "draw_date": draw_date.isoformat(),
        "mains": mains,
        "powerball": powerball,
        "jackpot_advertised": jackpot,
        "dividends": [],
        "source": "The Lott (public results page)",
        "source_url": THE_LOTT_RESULTS,
        "fetched_at": db.utc_now(),
        "is_manual": 0,
    }


# --------------------------------------------------------------------------- #
# Source 3: National-Lottery mirror (results + dividends)
# --------------------------------------------------------------------------- #
def fetch_national_lottery_page() -> list[dict]:
    html = _get(NLC_RESULTS)
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ", strip=True)

    records: list[dict] = []

    latest_box = soup.select_one(".mainResult")
    if latest_box is not None:
        header = latest_box.select_one("span.h2")
        header_text = header.get_text(" ", strip=True) if header else ""
        draw_match = re.search(r"Draw\s+(\d{3,5})", header_text)
        if draw_match:
            draw_date = parse_long_date(header_text)
            balls = latest_box.select("li.ball")
            mains, pbs = [], []
            for ball in balls:
                label = ball.get_text(strip=True)
                if not re.fullmatch(r"\d{1,2}", label):
                    continue
                if "powerball" in " ".join(ball.get("class", [])).lower():
                    pbs.append(int(label))
                else:
                    mains.append(int(label))
            jackpot = None
            jt = latest_box.get_text(" ", strip=True)
            jm = re.search(r"Jackpot:\s*\$\s*([\d,]+)", jt)
            if jm:
                jackpot = _money(jm.group(1))
            if draw_date and pbs and not validate_draw(sorted(mains), pbs[-1]):
                records.append(
                    {
                        "draw_number": int(draw_match.group(1)),
                        "draw_date": draw_date.isoformat(),
                        "mains": sorted(mains),
                        "powerball": pbs[-1],
                        "jackpot_advertised": jackpot,
                        "dividends": [],
                        "source": "australia.national-lottery.com",
                        "source_url": NLC_RESULTS,
                        "fetched_at": db.utc_now(),
                        "is_manual": 0,
                    }
                )

    default_year = int(records[0]["draw_date"][:4]) if records else date.today().year
    for box in soup.select(".previousResults .flexBox.resultInner"):
        date_node = box.select_one(".date")
        balls = box.select("li.ball")
        if date_node is None or not balls:
            continue
        node_text = date_node.get_text(" ", strip=True)
        draw_match = re.search(r"Draw\s+(\d{3,5})", node_text)
        draw_date = parse_long_date(node_text, default_year=default_year)
        if not draw_match or draw_date is None:
            continue
        mains, pbs = [], []
        for ball in balls:
            label = ball.get_text(strip=True)
            if not re.fullmatch(r"\d{1,2}", label):
                continue
            if "powerball" in " ".join(ball.get("class", [])).lower():
                pbs.append(int(label))
            else:
                mains.append(int(label))
        if not pbs or validate_draw(sorted(mains), pbs[-1]):
            continue
        if records and draw_date > date.fromisoformat(records[0]["draw_date"]):
            # Year inference produced a future date for an older draw.
            draw_date = draw_date.replace(year=draw_date.year - 1)
        records.append(
            {
                "draw_number": int(draw_match.group(1)),
                "draw_date": draw_date.isoformat(),
                "mains": sorted(mains),
                "powerball": pbs[-1],
                "jackpot_advertised": None,
                "dividends": [],
                "source": "australia.national-lottery.com",
                "source_url": NLC_RESULTS,
                "fetched_at": db.utc_now(),
                "is_manual": 0,
            }
        )

    if not records:
        raise CollectionError(f"no draws parsed from {NLC_RESULTS}")
    return records


def fetch_national_lottery_dividends(draw_date: str) -> dict:
    d = date.fromisoformat(draw_date)
    url = NLC_DIVIDENDS.format(d=d.day, m=d.month, y=d.year)
    html = _get(url)
    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("table.prizebreakdown")
    if table is None:
        raise CollectionError(f"no prize breakdown table at {url}")

    dividends = []
    for row in table.select("tbody tr"):
        cells = row.select("td")
        if len(cells) < 4:
            continue
        try:
            division = int(cells[0].get_text(strip=True))
        except ValueError:
            continue
        prize = _money(cells[2].get_text(strip=True)) or 0.0
        winners_text = cells[3].get_text(strip=True).replace(",", "")
        winners = int(winners_text) if winners_text.isdigit() else 0
        pool = _money(cells[4].get_text(strip=True)) if len(cells) > 4 else prize * winners
        dividends.append(
            {
                "division": division,
                "label": cells[1].get_text(" ", strip=True),
                "prize": prize,
                "winners": winners,
                "pool": pool or 0.0,
                "jackpotted_to": (
                    int(m.group(1))
                    if (m := re.search(r"Draw\s+(\d+)", cells[4].get_text(" ", strip=True)
                                       if len(cells) > 4 else ""))
                    else None
                ),
            }
        )

    rolled_to = next(
        (d_["jackpotted_to"] for d_ in dividends if d_["jackpotted_to"]), None
    )
    return {
        "dividends": sorted(dividends, key=lambda x: x["division"]),
        "jackpot_rolled_to": rolled_to,
        "source_url": url,
    }


# --------------------------------------------------------------------------- #
# Aggregation / persistence
# --------------------------------------------------------------------------- #
def fetch_nlc_draw_by_date(target: date) -> dict:
    """One historical draw from National-Lottery's per-date page.

    The page states its own draw number, so nothing has to be inferred from a
    sequence, and it carries the full dividend table as well as the numbers.
    """
    url = NLC_DIVIDENDS.format(d=target.day, m=target.month, y=target.year)
    html = _get(url)
    soup = BeautifulSoup(html, "html.parser")

    header_text = ""
    box = soup.select_one(".mainResult")
    if box is not None:
        node = box.select_one("span.h2")
        header_text = node.get_text(" ", strip=True) if node else box.get_text(" ", strip=True)
    if not header_text:
        og = soup.find("meta", attrs={"property": "og:title"})
        header_text = og.get("content", "") if og else ""

    draw_match = re.search(r"Draw\s+(\d{3,5})", header_text)
    if not draw_match:
        raise CollectionError(f"no draw number on {url}")
    draw_number = int(draw_match.group(1))

    draw_date = parse_long_date(header_text) or target

    balls = box.select("li.ball") if box is not None else soup.select("li.ball")
    mains, pbs = [], []
    for node in balls:
        label = node.get_text(strip=True)
        if not re.fullmatch(r"\d{1,2}", label):
            continue
        if "powerball" in " ".join(node.get("class", [])).lower():
            pbs.append(int(label))
        else:
            mains.append(int(label))
    if not pbs:
        raise CollectionError(f"no Powerball parsed on {url}")

    problems = validate_draw(sorted(mains), pbs[-1])
    if problems:
        raise CollectionError(f"invalid draw on {url}: " + "; ".join(problems))

    dividends: list[dict] = []
    table = soup.select_one("table.prizebreakdown")
    if table is not None:
        for row in table.select("tbody tr"):
            cells = row.select("td")
            if len(cells) < 4:
                continue
            try:
                division = int(cells[0].get_text(strip=True))
            except ValueError:
                continue
            prize = _money(cells[2].get_text(strip=True)) or 0.0
            winners_text = cells[3].get_text(strip=True).replace(",", "")
            winners = int(winners_text) if winners_text.isdigit() else 0
            dividends.append(
                {
                    "division": division,
                    "label": cells[1].get_text(" ", strip=True),
                    "prize": prize,
                    "winners": winners,
                    "pool": prize * winners,
                    "jackpotted_to": None,
                }
            )

    rolled_to = None
    if table is not None:
        rolled = re.search(r"Jackpotted to\s+Draw\s+(\d+)", table.get_text(" ", strip=True))
        if rolled:
            rolled_to = int(rolled.group(1))

    jackpot = None
    if box is not None:
        jm = re.search(r"Jackpot:\s*\$\s*([\d,]+)", box.get_text(" ", strip=True))
        if jm:
            jackpot = _money(jm.group(1))

    return {
        "draw_number": draw_number,
        "draw_date": draw_date.isoformat(),
        "mains": sorted(mains),
        "powerball": pbs[-1],
        "jackpot_advertised": jackpot,
        "jackpot_rolled_to": rolled_to,
        "dividends": sorted(dividends, key=lambda d: d["division"]),
        "source": "australia.national-lottery.com (per-draw page)",
        "source_url": url,
        "fetched_at": db.utc_now(),
        "is_manual": 0,
    }


def backfill_history(weeks: int = 52, progress_cb=None) -> dict:
    """Walk backwards week by week, storing any draw not already held.

    Only Thursdays are requested (the draw day). A missing or unparseable week is
    recorded as an error and skipped -- nothing is invented to fill a gap.
    """
    weeks = max(1, min(int(weeks), 260))
    latest = db.query_one("SELECT draw_date, draw_number FROM draws ORDER BY draw_number DESC LIMIT 1")
    anchor = date.fromisoformat(latest["draw_date"]) if latest else date.today()
    while anchor.weekday() != GAME.draw_weekday:
        anchor -= timedelta(days=1)

    added = skipped = errors = 0
    messages: list[str] = []
    for step in range(weeks):
        target = anchor - timedelta(days=7 * step)
        if progress_cb:
            progress_cb(step, weeks, target.isoformat())
        exists = db.query_one("SELECT draw_number FROM draws WHERE draw_date = ?", (target.isoformat(),))
        if exists:
            skipped += 1
            continue
        try:
            record = fetch_nlc_draw_by_date(target)
            inserted, _ = store_draw(record, fetch_dividends=False)
            added += int(inserted)
            skipped += int(not inserted)
        except Exception as exc:  # noqa: BLE001 - reported per draw
            errors += 1
            messages.append(f"{target.isoformat()}: {exc}")

    db.log_update(
        "draws", "national_lottery_backfill", "ok" if added else "skipped",
        f"{weeks} weeks scanned, {added} added, {skipped} already present, {errors} failed"
        + (("; " + "; ".join(messages[:5])) if messages else ""),
        added=added, skipped=skipped,
    )
    return {"added": added, "skipped": skipped, "errors": errors, "messages": messages}


def collect_latest(prefer: str = "auto") -> dict:
    """Try each source in order; report which one worked (or all failures)."""
    attempts: list[dict] = []
    order = [
        ("the_lott_api", fetch_the_lott_api),
        ("the_lott_html", fetch_the_lott_html),
        ("national_lottery", lambda: fetch_national_lottery_page()[0]),
    ]
    if prefer != "auto":
        order.sort(key=lambda item: 0 if item[0] == prefer else 1)

    for name, fn in order:
        try:
            record = fn()
            record["source_key"] = name
            attempts.append({"source": name, "status": "ok", "error": None})
            record["attempts"] = attempts
            return record
        except Exception as exc:  # noqa: BLE001 - surfaced to the user
            attempts.append({"source": name, "status": "error", "error": str(exc)})

    raise CollectionError(
        "every official source failed: "
        + "; ".join(f"{a['source']}: {a['error']}" for a in attempts)
    )


def store_draw(record: dict, fetch_dividends: bool = True) -> tuple[bool, bool]:
    """Insert or update a draw. Returns (inserted, updated).

    An existing row is only refreshed for fields that are actually available in
    the new record -- a failed dividends fetch never blanks stored dividends.
    """
    problems = validate_draw(record["mains"], record["powerball"])
    if problems:
        raise ValueError("refusing to store an invalid draw: " + "; ".join(problems))

    dividends = record.get("dividends") or []
    rolled_to = record.get("jackpot_rolled_to")

    if not dividends and fetch_dividends and record.get("draw_date"):
        try:
            extra = fetch_national_lottery_dividends(record["draw_date"])
            dividends = extra["dividends"]
            rolled_to = extra.get("jackpot_rolled_to")
        except Exception:  # noqa: BLE001 - dividends are optional enrichment
            dividends = []

    existing = db.query_one("SELECT * FROM draws WHERE draw_number = ?", (record["draw_number"],))
    now = db.utc_now()

    div1_prize = None
    div1_winners = None
    if dividends:
        div1 = next((d for d in dividends if d["division"] == 1), None)
        if div1:
            div1_prize = div1.get("prize")
            div1_winners = div1.get("winners")
    jackpot_won = (div1_prize or 0.0) * (div1_winners or 0) if div1_prize else None

    if existing is None:
        db.execute(
            """INSERT INTO draws (draw_number, draw_date, mains_json, powerball,
                   jackpot_advertised, jackpot_won, jackpot_rolled_to, dividends_json,
                   div1_prize, div1_winners, source, source_url, fetched_at,
                   last_checked_at, is_manual, notes, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record["draw_number"],
                record["draw_date"],
                json.dumps(record["mains"]),
                record["powerball"],
                record.get("jackpot_advertised"),
                jackpot_won,
                rolled_to,
                json.dumps(dividends) if dividends else None,
                div1_prize,
                div1_winners,
                record.get("source", "unknown"),
                record.get("source_url"),
                record.get("fetched_at") or now,
                now,
                int(record.get("is_manual", 0)),
                record.get("notes"),
                now,
                now,
            ),
        )
        return True, False

    if dividends:
        db.execute(
            """UPDATE draws SET dividends_json = ?, div1_prize = ?, div1_winners = ?,
                   jackpot_won = ?, jackpot_rolled_to = ?, div1_prize = ?,
                   jackpot_advertised = COALESCE(?, jackpot_advertised),
                   source = ?, source_url = ?, last_checked_at = ?, updated_at = ?
               WHERE draw_number = ?""",
            (
                json.dumps(dividends),
                div1_prize,
                div1_winners,
                jackpot_won,
                rolled_to,
                div1_prize,
                record.get("jackpot_advertised"),
                record.get("source", existing["source"]),
                record.get("source_url", existing["source_url"]),
                now,
                now,
                record["draw_number"],
            ),
        )
        return False, True

    db.execute(
        "UPDATE draws SET last_checked_at = ?, updated_at = ? WHERE draw_number = ?",
        (now, now, record["draw_number"]),
    )
    return False, False


def update_draws(max_draws: int = 10) -> dict:
    """Fetch the most recent draws and persist them. Never deletes anything."""
    records = fetch_national_lottery_page()[: max(1, max_draws)]
    added = updated = skipped = 0
    for record in records:
        try:
            inserted, changed = store_draw(record, fetch_dividends=not record["dividends"])
            added += int(inserted)
            updated += int(changed)
            skipped += int(not inserted and not changed)
        except Exception as exc:  # noqa: BLE001
            db.log_update("draws", "national_lottery", "error", f"draw {record['draw_number']}: {exc}")
    message = f"{len(records)} draws read, {added} added, {updated} refreshed, {skipped} unchanged"
    db.log_update("draws", "national_lottery", "ok" if added or updated else "skipped", message,
                  added, updated, skipped)
    return {"added": added, "updated": updated, "skipped": skipped, "records": len(records)}


def correct_draw(
    draw_number: int,
    mains: list[int] | None = None,
    powerball: int | None = None,
    draw_date: str | None = None,
    jackpot_advertised: float | None = None,
    reason: str = "",
) -> dict:
    """Deliberate correction of a stored draw, with the previous values kept.

    Unlike a refresh (which never touches stored numbers), this is an explicit,
    user-confirmed edit. The prior values are written into ``notes`` and the
    change is logged, so a correction is always visible afterwards.
    """
    row = db.query_one("SELECT * FROM draws WHERE draw_number = ?", (int(draw_number),))
    if row is None:
        raise ValueError(f"draw {draw_number} is not stored")

    current_mains = json.loads(row["mains_json"])
    new_mains = sorted(int(n) for n in (mains if mains is not None else current_mains))
    new_pb = int(powerball if powerball is not None else row["powerball"])
    problems = validate_draw(new_mains, new_pb)
    if problems:
        raise ValueError("; ".join(problems))

    new_date = draw_date or row["draw_date"]
    previous = json.dumps(
        {
            "mains": current_mains,
            "powerball": row["powerball"],
            "draw_date": row["draw_date"],
            "jackpot_advertised": row["jackpot_advertised"],
        },
        sort_keys=True,
    )
    stamp = db.utc_now()
    audit = f"Corrected {stamp} (previous: {previous})" + (f" Reason: {reason}" if reason else "")
    notes = f"{row['notes']} | {audit}" if row["notes"] else audit

    db.execute(
        """UPDATE draws SET mains_json = ?, powerball = ?, draw_date = ?,
               jackpot_advertised = COALESCE(?, jackpot_advertised),
               notes = ?, is_manual = 1, updated_at = ?
           WHERE draw_number = ?""",
        (
            json.dumps(new_mains),
            new_pb,
            new_date,
            jackpot_advertised,
            notes,
            stamp,
            int(draw_number),
        ),
    )
    db.log_update("manual", "correction", "ok", f"draw {draw_number} corrected. {audit}")
    return {"draw_number": int(draw_number), "previous": json.loads(previous)}


def fill_missing_dividends(limit: int = 25) -> dict:
    """Re-fetch dividend tables for draws stored without them.

    Numbers are never touched -- only the prize breakdown and the Division 1
    record are refreshed from the official per-draw page.
    """
    rows = db.query(
        "SELECT * FROM draws WHERE dividends_json IS NULL ORDER BY draw_number DESC LIMIT ?",
        (int(limit),),
    )
    filled = failed = 0
    errors: list[str] = []
    for row in rows.to_dict("records"):
        record = {
            "draw_number": int(row["draw_number"]),
            "draw_date": row["draw_date"],
            "mains": json.loads(row["mains_json"]),
            "powerball": int(row["powerball"]),
            "jackpot_advertised": row["jackpot_advertised"],
            "dividends": [],
            "source": row["source"],
            "source_url": row["source_url"],
            "fetched_at": row["fetched_at"],
            "is_manual": int(row["is_manual"] or 0),
        }
        try:
            _, updated = store_draw(record, fetch_dividends=True)
            filled += int(bool(updated))
            if not updated:
                failed += 1
                errors.append(f"draw {row['draw_number']}: no dividend table available")
        except Exception as exc:  # noqa: BLE001 - reported per draw
            failed += 1
            errors.append(f"draw {row['draw_number']}: {exc}")

    db.log_update(
        "draws", "dividends_repair", "ok" if filled else "error",
        f"{filled} dividend tables filled, {failed} could not be read"
        + (("; " + "; ".join(errors[:5])) if errors else ""),
        updated=filled,
    )
    return {"filled": filled, "failed": failed, "errors": errors}


def next_draw_number(last_draw_number: int | None) -> int:
    """Powerball draw numbers are sequential, so the next one is predictable."""
    return int(last_draw_number) + 1 if last_draw_number else 1


def next_draw_date(last_draw_date: str | None = None) -> date:
    """Next Thursday on/after the day after the most recent draw."""
    if last_draw_date:
        base = date.fromisoformat(last_draw_date) + timedelta(days=1)
    else:
        base = date.today()
    while base.weekday() != GAME.draw_weekday:
        base += timedelta(days=1)
    return base


def fetch_next_jackpot() -> dict | None:
    """Best-effort advertised jackpot for the upcoming draw.

    Returns None when no page can be read or parsed -- the UI then shows
    'unavailable' rather than an invented figure.
    """
    for url in (LOTTO_NET_GAME, NLC_GAME):
        try:
            html = _get(url)
        except CollectionError:
            continue
        text = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)

        match = re.search(
            r"Next\s+Jackpot\s*(?:AU)?\$\s*([\d.,]+)\s*(Million|Billion)?",
            text,
            re.IGNORECASE,
        )
        amount = None
        if match:
            base = _money(match.group(1))
            scale_word = (match.group(2) or "").lower()
            if base is not None:
                if scale_word == "million":
                    amount = base * 1_000_000
                elif scale_word == "billion":
                    amount = base * 1_000_000_000
                else:
                    amount = base
        if not amount or amount < 1_000_000:
            continue
        return {"jackpot": amount, "source_url": url, "fetched_at": db.utc_now()}
    return None
