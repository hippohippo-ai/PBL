"""SQLite access layer.

Deliberately thin: connection management, schema bootstrap and small helpers.
Domain logic lives in ``services/`` and ``engine/``.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterable, Sequence

import pandas as pd

from config import DB_PATH, SCHEMA_PATH


def utc_now() -> str:
    """Single source of truth for timestamps (UTC, second precision, ISO-ish)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect(db_path=None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def get_conn(db_path=None):
    conn = connect(db_path)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path=None) -> None:
    """Create the database and all tables. Safe to call on every start."""
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_conn(db_path) as conn:
        conn.executescript(schema)


def query(sql: str, params: Sequence[Any] = (), db_path=None) -> pd.DataFrame:
    with get_conn(db_path) as conn:
        return pd.read_sql_query(sql, conn, params=tuple(params))


def query_rows(sql: str, params: Sequence[Any] = (), db_path=None) -> list[sqlite3.Row]:
    with get_conn(db_path) as conn:
        return conn.execute(sql, tuple(params)).fetchall()


def query_one(sql: str, params: Sequence[Any] = (), db_path=None) -> sqlite3.Row | None:
    rows = query_rows(sql, params, db_path)
    return rows[0] if rows else None


def execute(sql: str, params: Sequence[Any] = (), db_path=None) -> int:
    with get_conn(db_path) as conn:
        cur = conn.execute(sql, tuple(params))
        return cur.rowcount


def executemany(sql: str, seq: Iterable[Sequence[Any]], db_path=None) -> int:
    with get_conn(db_path) as conn:
        cur = conn.executemany(sql, [tuple(p) for p in seq])
        return cur.rowcount


def log_update(
    kind: str,
    source: str | None,
    status: str,
    message: str = "",
    added: int = 0,
    updated: int = 0,
    skipped: int = 0,
    db_path=None,
) -> None:
    """Record the outcome of an automated or manual collection attempt."""
    execute(
        "INSERT INTO data_updates (ts, kind, source, status, message, added, updated, skipped)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (utc_now(), kind, source, status, message[:2000], added, updated, skipped),
        db_path,
    )


def get_setting(key: str, default: str | None = None, db_path=None) -> str | None:
    row = query_one("SELECT value FROM settings WHERE key = ?", (key,), db_path)
    return row["value"] if row else default


def set_setting(key: str, value: str, db_path=None) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value,"
            " updated_at = excluded.updated_at",
            (key, value, utc_now()),
        )


__all__ = [
    "connect",
    "get_conn",
    "init_db",
    "query",
    "query_one",
    "query_rows",
    "execute",
    "executemany",
    "log_update",
    "get_setting",
    "set_setting",
    "utc_now",
]
