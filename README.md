# Australian Powerball Analytics Workbench

A local, long-running statistical experiment for the Australian Powerball game
(7 numbers from 35 + 1 Powerball from 20). It generates reproducible tickets,
computes exact odds, records every prediction before the draw, settles it against
the real result, and backtests strategies honestly against each other.

**It is not a prediction service.** Every strategy has the same chance of winning.
The point of the workbench is to *measure* that, over hundreds of draws, instead of
guessing.

---

## Quick start (Windows)

1. Install Python 3.12+ from <https://www.python.org/downloads/> and tick
   **"Add python.exe to PATH"**.
2. Double-click **`run.bat`**.

The first run creates `.venv`, installs dependencies and opens
<http://127.0.0.1:8501>. Later runs reuse the environment. Everything is stored in
`data/powerball.db`, which survives restarts.

Manual start:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

## Pages

| Page | What it does |
|---|---|
| **Dashboard** | Advertised next jackpot, next draw, latest result, lifetime staked/returned/ROI, recent tickets, data freshness |
| **Number Generator** | Standard or PowerHit, 1–50 entries, seed or auto seed, 7 strategies, full reproducible environment record, CSV export, save-as-experiment |
| **Probability & EV** | Exact per-division odds, multi-game probabilities, Standard vs PowerHit at equal spend, expected value, jackpot sensitivity, Monte Carlo with cross-check |
| **Historical Draws** | Official results with source + timestamps, dividend breakdowns, week-by-week backfill, frequency/odd-even/low-high/sum analysis, manual entry, CSV import/export, integrity checks |
| **Prediction Sources** | Fetches public prediction pages (robots.txt checked), stores each capture, shows consensus and overlap, previews Follow/Blend/Reverse, allows manual entry |
| **Experiment Tracker** | Immutable prediction records, automatic settlement, strategy leaderboard with confidence intervals, seed performance |
| **Backtesting** | Walk-forward comparison over any draw window, identical stake, pure-random baseline, paired bootstrap intervals |

**Language:** the whole interface switches between English and 简体中文 with the selector at the top of the sidebar. The choice is stored in the SQLite `settings` table, so it survives a restart. Database values keep stable identifiers (strategy slugs, division numbers), never translated labels.

## The maths

Total outcome space:

```
C(35,7) × 20 = 6,724,520 × 20 = 134,490,400
```

Each division is counted exactly, never estimated from history:
`C(7,k) × C(28,7−k) × (1 or 19 for the Powerball)`.

| Div | Match | Winning combinations | Exact odds | Published odds |
|---|---|---|---|---|
| 1 | 7 + PB | 1 | 134,490,400 | 1 in 134,490,400 |
| 2 | 7 | 19 | 7,078,442.11 | 1 in 7,078,443 |
| 3 | 6 + PB | 196 | 686,175.51 | 1 in 686,176 |
| 4 | 6 | 3,724 | 36,114.50 | 1 in 36,115 |
| 5 | 5 + PB | 7,938 | 16,942.61 | 1 in 16,943 |
| 6 | 4 + PB | 114,660 | 1,172.95 | 1 in 1,173 |
| 7 | 5 | 150,822 | 891.72 | 1 in 892 |
| 8 | 3 + PB | 716,625 | 187.67 | 1 in 188 |
| 9 | 2 + PB | 2,063,880 | 65.16 | 1 in 66 |
| — | Any prize | 3,057,865 | 43.98 | 1 in 44 |

The suite asserts these against the operator's published table, so a rule change
cannot silently break the maths.

### PowerHit

A PowerHit is **20 standard games**: one fixed set of 7 main numbers paired with
every possible Powerball (1–20). The Powerball is therefore guaranteed, but all 20
games share the same main numbers, so the whole entry still needs at least two
matching main numbers to win anything.

- Cost = 20 × game price ($31.50 at $1.575 per game).
- Division 1 chance per entry = 1 in C(35,7) = 1 in 6,724,520 — exactly 20× a
  single standard game, because 20 combinations are covered.
- Any-prize chance per entry ≈ 43.2% (1 in 2.32).
- One entry can win **several divisions at once**: with 5 mains matched it collects
  Division 5 (the Powerball game) *plus* 19 × Division 7; with 7 mains, Division 1
  *plus* 19 × Division 2. This is the operator's "chance to win across multiple
  prize divisions"; the engine models the expected winning-game counts exactly.
- With fixed per-winner prizes, its expected value is identical to 20 standard
  games at the same price. When the observed dividend table lets the model dilute
  a pool by the ticket set's own winners, a PowerHit's correlated wins (19 games
  in Division 2, for example) reduce its expected share, so that identity no
  longer holds exactly. A test covers the fixed-prize identity.

The Probability page compares both bet types at an identical budget and shows how
the modelled ROI changes with the jackpot. At an exceptional advertised jackpot
the model can cross zero before sharing, taxes and the risk of a split; that is a
modelling result, not a forecast or an edge.

### Expected value

```
EV = Σ (P(division) × expected prize for that division) − total cost
```

All nine Australian Powerball divisions are pari-mutuel, so per-winner amounts are
estimates. The model uses the most recent observed dividends for Divisions 2–9 by
default, lets you override any division, and lets you set how many winners share
Division 1. The jackpot field defaults to the next advertised jackpot when
available, falling back to the latest observed Division 1 amount. When a dividend
table includes both the pool and the winner count, lower divisions are diluted by
the ticket set's own expected winners; overrides and the Division 1 assumption are
final per-winner amounts and are never diluted. Every figure is labelled as an
estimate; break-even jackpots are shown for reference, not as advice.

## Reproducibility contract

A seed alone is not enough. Every saved experiment stores the complete environment:

| Field | Example |
|---|---|
| Seed (as entered / normalised) | `20261202` / `20261202` |
| PRNG | PCG64 (NumPy bit generator), `numpy.random.Generator` |
| Algorithm | `historical_frequency/standard` |
| Algorithm version | `1.1.0` |
| Historical data cutoff | Draw 1540 |
| Cutoff hash | `sha256-16` of the exact history used |
| Parameters | strategy, pools, price, smoothing, recommendation sources |
| Recommendation captures | source, URL, fetch time, extracted set |
| History snapshot | frequency counts visible at generation time |

The same seed with a different cutoff, version or entry count legitimately
produces different numbers — which is why all of it is recorded. String seeds are
hashed with SHA-256 (not `hash()`, which is salted per process).

## Data sources and compliance

**Official results.** Tried in order:

1. The Lott JSON API (`data.api.thelott.com`) — authoritative, but behind bot
   protection and frequently returns HTTP 403 to non-browser clients. A rejection
   is logged and **not** worked around.
2. The Lott public results page (HTML; rendered client-side, so often unparseable).
3. `australia.national-lottery.com` results + prize-dividend pages — an independent
   mirror that publishes the same draws including all nine division amounts.

Every stored draw keeps `source`, `source_url`, `fetched_at` and
`last_checked_at`. A failed fetch never overwrites or deletes stored data; only
fields actually present in a successful response are updated.

**Prediction sources.** Three sites that publish a machine-readable number list:

| Source | Page | Extraction |
|---|---|---|
| Lotto Deamon | `lottodeamon.com/predictions/au_powerball` | top 7 of its explicit "hot numbers" sentence |
| LottoSter | `lottoster.com/au/powerbal-aust/forecaster` | top 7 of its most-repeated numbers table |
| SmartLottos | `smartlottos.com/au/powerball/smart-pick` | top 7 of its hot-number block |

Behaviour:

- `robots.txt` is fetched and checked before every request (generic `*` rules).
- One request per source per run, with a delay between requests to the same host.
- No login, captcha solving, proxy rotation or anti-bot circumvention.
- Parsing is strict. If a number set cannot be located confidently the source is
  recorded as **failed** and no numbers are invented; the previous capture is kept
  and manual entry is offered.
- Each capture stores the extraction method and a page excerpt for audit.

What these sites publish is a frequency-derived candidate list, not a guaranteed
ticket. That is recorded as the `method` on every capture, so nobody can later
claim a site "predicted" something it did not.

## Integrity guarantees

- **Immutability.** SQLite triggers reject any `UPDATE` to an experiment's
  numbers, seed, strategy, bet type, entry count, target draw or algorithm fields,
  and to a prediction's numbers. Settlement lives in a separate table.
- **Write-before-draw.** Experiments are saved against a target draw number; they
  stay `open` until that draw is stored, then settle automatically.
- **Validation.** Draw numbers, uniqueness, ranges, pool bounds and dividend
  structure are checked before any write.
- **No look-ahead.** The backtester passes each target draw only the draws that
  precede it, and prediction strategies only receive captures stored for that
  specific draw. Draws without a capture are counted as *skipped*, never filled in.
- **Advertised vs actual jackpot.** `jackpot_advertised` (pre-draw estimate) and
  `div1_prize`/`jackpot_won` (what was actually paid, 0 when it rolls over) are
  separate columns. The UI shows both.

## Strategies

| Strategy | What it does | Tier |
|---|---|---|
| Pure Random | Uniform draw over all combinations | Baseline |
| Balanced Random | Rejection sampling for odd/even, low/high, sum, run length | Experimental |
| Historical Frequency | Laplace-smoothed frequency weights at the cutoff | Experimental |
| Website Follow | Adopts one source's published numbers | Experimental |
| Website Blend | Consensus-weighted combination of sources | Experimental |
| Reverse Prediction | Avoids numbers the sources recommend | Experimental |
| Anti-Popularity | Avoids birth dates, month numbers, runs, all-low sets | Experimental |

Each carries an explicit note in the UI that it cannot improve the chance of
winning. Reverse and Anti-Popularity are framed correctly: reducing shared prizes
is a *payout-sharing* effect, not a probability effect.

## Testing

```bash
.venv\Scripts\python.exe -m pytest tests -q
```

96 tests cover:

- exact combination counts and odds against the published table,
- classification of every match pattern into the correct division,
- PowerHit distribution, multi-division payouts, and the 20× Division 1 relationship,
- PowerHit EV equalling 20 standard games under fixed prizes,
- observed-dividend dilution, final overrides, and the explicit Monte Carlo jackpot,
- seed reproducibility, string-seed hashing, distinctness, range/sort validity,
- strategy constraints (balance, anti-popularity, cutoff dependence),
- expected value arithmetic and break-even consistency,
- look-ahead protection in backtests,
- database idempotency, rejection of invalid draws, audited corrections, and immutability
  triggers,
- every page rendering against a seeded database (including a live generate-and-save flow),
- translation completeness: every `t("...")` literal in `app.py`, `pages/` and `ui/` (resolved
  by the AST, so concatenated strings are checked as written) and every domain label has a
  Chinese entry, with `{placeholders}` preserved.

## Layout

```
powerball_workbench/
├── app.py                  Streamlit entry + navigation + sidebar refresh
├── config.py               game rules, prices, strategies, sources, disclaimers
├── requirements.txt
├── run.bat                 Windows one-click launcher
├── database/
│   ├── schema.sql          tables, indexes, immutability triggers
│   └── db.py               connections, init, logging helpers
├── engine/
│   ├── probability.py      exact combinatorics
│   ├── generator.py        deterministic generation + environment record
│   ├── strategies.py       recommendation aggregation, popularity model
│   ├── expected_value.py   EV, ROI, jackpot sensitivity, break-even
│   ├── matching.py         ticket-vs-draw scoring
│   ├── backtesting.py      walk-forward runs + bootstrap statistics
│   └── monte_carlo.py      fast sampler + brute-force validator
├── collectors/
│   ├── official_results.py official draws and dividends
│   └── prediction_sources.py  robots-aware prediction capture
├── services/
│   ├── experiment_tracker.py  create / settle / aggregate
│   ├── data_updater.py        refresh orchestration, CSV, dashboard context
│   └── scheduler.py           hourly due-check background refresher
├── pages/                  one module per UI page
├── ui/                     theme + components
└── tests/
```

## Configuration

Everything changeable lives in `config.py`:

```python
GameConfig(main_pool=35, main_pick=7, powerball_pool=20,
           price_per_game=1.575, powerhit_games=20)
```

Division rules are declarative `DivisionRule(division, mains_matched,
powerball_matched, label)` entries, so a future format change is a config edit
plus a test update. `POWERBALL_DB_PATH` overrides the database location.

Pricing note: `$1.575` per standard game is The Lott's advertised price from Draw
1538 (6 November 2025), which includes agent commission. Lotterywest sets its own
price in WA — override it in `config.py` if your local price differs.

## Automatic updates

The app starts one background thread that checks hourly whether the last
successful refresh is more than six hours old (draws are weekly, so this is
plenty). A failed check logs to `data_updates` and changes nothing. The sidebar
also has manual *Refresh official draws* and *Refresh predictions* buttons.

## Limitations, stated plainly

- Division 2–9 prize figures default to the latest observed dividends; they are
  estimates for a future draw, and the UI says so wherever they appear.
- The prediction sources publish hot-number lists, not a single guaranteed ticket;
  the extraction method is recorded on every capture.
- Website strategies only backtest across draws where a capture existed. With a
  fresh install that is zero draws until you collect predictions weekly.
- The independent-games multi-ticket model is exact for games drawn with
  replacement. Saved tickets are distinct, so the any-prize probability is an
  approximation; expected prize counts remain exact by linearity. No strict error
  bound is claimed.
- A lottery ROI cannot be estimated from a realistic sample. That is a property of
  the game (Division 1 carries the expectation), not a gap in this tool — which is
  why sample size and confidence intervals are reported on every comparison.
- Not affiliated with The Lott, Lotterywest or any lottery operator. Verify all
  results with the official operator before acting on them.
