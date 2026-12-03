-- Australian Powerball Analytics Workbench
-- SQLite schema.  Every table carries provenance (source + timestamps).
-- Experiment and prediction rows are append-only: triggers reject any edit to
-- the fields that define a generated ticket.

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- --------------------------------------------------------------------------
-- Official draw results
-- --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS draws (
    draw_number        INTEGER PRIMARY KEY,
    draw_date          TEXT NOT NULL,              -- ISO yyyy-mm-dd
    mains_json         TEXT NOT NULL,              -- JSON list, 7 sorted ints
    powerball          INTEGER NOT NULL,
    -- The advertised (pre-draw) jackpot is deliberately separate from what was
    -- actually won: a jackpot that rolls over is an estimate, not a payout.
    jackpot_advertised REAL,
    jackpot_won        REAL,                       -- total actually paid in Div 1
    jackpot_rolled_to  INTEGER,                    -- draw number the jackpot rolled to
    dividends_json     TEXT,                       -- JSON list of 9 division records
    div1_prize         REAL,                       -- convenience copy of Div 1 amount
    div1_winners       INTEGER,
    source             TEXT NOT NULL,
    source_url         TEXT,
    fetched_at         TEXT NOT NULL,
    last_checked_at    TEXT,
    is_manual          INTEGER NOT NULL DEFAULT 0,
    notes              TEXT,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_draws_date ON draws(draw_date);

-- --------------------------------------------------------------------------
-- Update / collection log  (surfaces "data freshness" in the UI)
-- --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS data_updates (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT NOT NULL,
    kind        TEXT NOT NULL,        -- 'draws' | 'predictions' | 'manual'
    source      TEXT,
    status      TEXT NOT NULL,        -- 'ok' | 'error' | 'skipped'
    message     TEXT,
    added       INTEGER DEFAULT 0,
    updated     INTEGER DEFAULT 0,
    skipped     INTEGER DEFAULT 0
);

-- --------------------------------------------------------------------------
-- Prediction source captures
-- --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS predictions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    source_slug  TEXT NOT NULL,
    source_name  TEXT NOT NULL,
    url          TEXT,
    draw_number  INTEGER,             -- target draw, when the source states it
    mains_json   TEXT NOT NULL,
    powerball    INTEGER,
    method       TEXT,                -- how the set was extracted
    raw_excerpt  TEXT,                -- evidence from the page
    is_manual    INTEGER NOT NULL DEFAULT 0,
    fetched_at   TEXT NOT NULL,
    notes        TEXT
);

CREATE INDEX IF NOT EXISTS idx_predictions_slug ON predictions(source_slug, fetched_at DESC);
CREATE INDEX IF NOT EXISTS idx_predictions_draw ON predictions(draw_number);

-- --------------------------------------------------------------------------
-- Experiments: an immutable record of one generated set of tickets
-- --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS experiments (
    experiment_id      TEXT PRIMARY KEY,
    created_at         TEXT NOT NULL,
    target_draw_number INTEGER,
    target_draw_date   TEXT,
    strategy           TEXT NOT NULL,
    bet_type           TEXT NOT NULL,
    ticket_count       INTEGER NOT NULL,
    games_count        INTEGER NOT NULL,
    cost               REAL NOT NULL,
    -- Full reproduction environment -------------------------------------------------
    seed               TEXT,            -- as entered by the user (int or string)
    seed_int           TEXT,            -- normalised 64-bit integer actually used
    prng               TEXT NOT NULL,
    algorithm          TEXT NOT NULL,
    algorithm_version  TEXT NOT NULL,
    hist_cutoff_draw   INTEGER,         -- only draws <= this were visible
    hist_cutoff_hash   TEXT,            -- sha256 of the cutoff history (anchor)
    params_json        TEXT,            -- every generation parameter
    recommendations_json TEXT,          -- prediction sets used, if any
    hist_snapshot_json TEXT,            -- frequency stats at generation time
    numbers_json       TEXT NOT NULL,   -- the generated games
    status             TEXT NOT NULL DEFAULT 'open',   -- open | settled
    notes              TEXT
);

CREATE INDEX IF NOT EXISTS idx_experiments_draw ON experiments(target_draw_number);
CREATE INDEX IF NOT EXISTS idx_experiments_strategy ON experiments(strategy);

CREATE TRIGGER IF NOT EXISTS trg_experiments_immutable
BEFORE UPDATE OF numbers_json, seed, seed_int, strategy, bet_type,
                 ticket_count, games_count, target_draw_number, algorithm,
                 algorithm_version, hist_cutoff_draw, params_json
ON experiments
BEGIN
    SELECT RAISE(ABORT,
        'experiment records are immutable: generated tickets cannot be altered after the fact');
END;

CREATE TRIGGER IF NOT EXISTS trg_experiments_no_replace
BEFORE INSERT ON experiments
WHEN EXISTS (SELECT 1 FROM experiments WHERE experiment_id = NEW.experiment_id)
BEGIN
    SELECT RAISE(ABORT, 'experiment_id already exists');
END;

-- --------------------------------------------------------------------------
-- Settlement of an experiment against a real draw (kept separate on purpose)
-- --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS experiment_results (
    experiment_id     TEXT PRIMARY KEY REFERENCES experiments(experiment_id) ON DELETE CASCADE,
    draw_number       INTEGER NOT NULL,
    settled_at        TEXT NOT NULL,
    best_matches      INTEGER NOT NULL,
    best_powerball    INTEGER NOT NULL,
    best_ticket_index INTEGER,
    best_division     INTEGER,
    cost              REAL NOT NULL,
    prize_total       REAL NOT NULL DEFAULT 0,
    net_profit        REAL NOT NULL DEFAULT 0,
    division_counts_json TEXT,
    detail_json       TEXT,
    notes             TEXT
);

CREATE INDEX IF NOT EXISTS idx_results_draw ON experiment_results(draw_number);

-- --------------------------------------------------------------------------
-- Saved settings (per-workbench preferences that must survive restarts)
-- --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS settings (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
