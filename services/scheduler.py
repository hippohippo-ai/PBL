"""Lightweight in-process refresher.

Powerball is drawn weekly, so a local workbench only needs to check the official
source occasionally. This starts one background thread (once per Streamlit
process) that asks the collector whether a refresh is due; the collector itself
decides based on the last successful update, so restarting the app cannot cause a
request storm and a failed fetch changes nothing.
"""

from __future__ import annotations

import threading
import time
import traceback

_STATE: dict = {"started": False, "thread": None, "last_run": None, "last_error": None}


def _loop(interval_seconds: int, due_hours: int) -> None:
    from services import data_updater

    # Give the app a moment to finish starting before touching the network.
    time.sleep(15)
    while True:
        try:
            if data_updater.auto_update_due(due_hours):
                result = data_updater.refresh_draws(max_draws=5)
                _STATE["last_run"] = result
        except Exception as exc:  # noqa: BLE001 - logged, never fatal
            _STATE["last_error"] = f"{exc}\n{traceback.format_exc(limit=2)}"
        time.sleep(interval_seconds)


def start(interval_minutes: int = 60, due_hours: int = 6) -> bool:
    if _STATE["started"]:
        return False
    thread = threading.Thread(
        target=_loop,
        args=(max(interval_minutes, 5) * 60, due_hours),
        name="powerball-refresher",
        daemon=True,
    )
    thread.start()
    _STATE["started"] = True
    _STATE["thread"] = thread
    return True


def status() -> dict:
    return {
        "running": _STATE["started"],
        "last_run": _STATE["last_run"],
        "last_error": _STATE["last_error"],
    }
