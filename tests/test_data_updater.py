"""Small data-updater behaviours used as UI modelling defaults."""

from __future__ import annotations

import json

from database import db
from services import data_updater


def test_next_jackpot_prefers_a_fresh_cache(temp_db, monkeypatch):
    db.set_setting("next_jackpot_json", json.dumps({"jackpot": 150_000_000.0}))
    db.set_setting("next_jackpot_ts", db.utc_now())

    def _network_should_not_run():
        raise AssertionError("fresh cache must not trigger a network request")

    monkeypatch.setattr(data_updater.official, "fetch_next_jackpot", _network_should_not_run)
    info = data_updater.next_jackpot()
    assert info == {"jackpot": 150_000_000.0}


def test_next_jackpot_fetches_and_caches_when_empty(temp_db, monkeypatch):
    fetched = {"jackpot": 80_000_000.0, "source_url": "https://example.invalid"}

    def _fetch():
        return fetched

    monkeypatch.setattr(data_updater.official, "fetch_next_jackpot", _fetch)
    assert data_updater.next_jackpot() == fetched
    assert json.loads(db.get_setting("next_jackpot_json")) == fetched
    assert db.get_setting("next_jackpot_ts")
