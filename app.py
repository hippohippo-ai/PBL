"""Australian Powerball Analytics Workbench -- Streamlit entry point.

Run locally with:
    streamlit run app.py
or double-click run.bat on Windows.
"""

from __future__ import annotations

import streamlit as st

st.set_page_config(
    page_title="Powerball Analytics Workbench",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

from config import DB_PATH  # noqa: E402
from database import db  # noqa: E402
from pages import (  # noqa: E402
    backtesting,
    dashboard,
    experiments,
    generator,
    history,
    predictions,
    probability,
)
from services import data_updater, scheduler  # noqa: E402
from ui.i18n import disclaimer_short, lang_selector, t  # noqa: E402
from ui.theme import inject  # noqa: E402

inject()
db.init_db()


@st.cache_resource
def _start_refresher() -> bool:
    """One background refresher per Streamlit process (disabled if it fails)."""
    try:
        return scheduler.start(interval_minutes=60, due_hours=6)
    except Exception:  # noqa: BLE001 - the app must run even without the worker
        return False


_start_refresher()

navigation = st.navigation(
    {
        t("Workbench"): [
            st.Page(
                dashboard.render,
                title=t("Dashboard"),
                icon="📊",
                url_path="dashboard",
                default=True,
            ),
            st.Page(
                generator.render, title=t("Number Generator"), icon="🎲", url_path="generator"
            ),
            st.Page(
                probability.render,
                title=t("Probability & EV"),
                icon="🧮",
                url_path="probability",
            ),
        ],
        t("Data"): [
            st.Page(history.render, title=t("Historical Draws"), icon="🗂️", url_path="history"),
            st.Page(
                predictions.render,
                title=t("Prediction Sources"),
                icon="🌐",
                url_path="predictions",
            ),
        ],
        t("Research"): [
            st.Page(
                experiments.render,
                title=t("Experiment Tracker"),
                icon="📈",
                url_path="experiments",
            ),
            st.Page(
                backtesting.render, title=t("Backtesting"), icon="🔬", url_path="backtesting"
            ),
        ],
    }
)

with st.sidebar:
    lang_selector()
    st.markdown(
        f"<div style='font-size:1.05rem;font-weight:700;letter-spacing:-.01em'>"
        f"{t('Powerball Workbench')}</div>"
        f"<div style='font-size:.74rem;color:#8B93A7;margin-bottom:1rem'>"
        f"{t('Australian Powerball · local SQLite')}</div>",
        unsafe_allow_html=True,
    )

    if st.button(t("Refresh official draws"), use_container_width=True, type="primary"):
        with st.spinner(t("Contacting official sources…")):
            result = data_updater.refresh_draws(max_draws=8)
        if result.get("error"):
            st.error(t("Failed: {error}", error=result["error"]))
        else:
            st.success(
                t(
                    "+{added} new · {updated} refreshed · {skipped} unchanged",
                    added=result["added"],
                    updated=result["updated"],
                    skipped=result["skipped"],
                )
            )

    if st.button(t("Refresh predictions"), use_container_width=True):
        with st.spinner(t("Reading prediction pages…")):
            results = data_updater.refresh_predictions()
        stored = sum(1 for r in results if r["status"] == "stored")
        failed = [r for r in results if r["status"] == "error"]
        st.success(t("{n} capture(s) stored", n=stored))
        if failed:
            st.warning(
                t("{n} source(s) unavailable — see Prediction Sources.", n=len(failed))
            )

    status = scheduler.status()
    if status["running"]:
        st.caption(
            t("Background refresher: hourly check, 6-hour minimum interval.")
        )
    if status["last_error"]:
        st.caption(t("Refresher issue: {error}", error=status["last_error"].splitlines()[0]))

    st.divider()
    draws = db.query_one("SELECT COUNT(*) AS n, MAX(draw_number) AS d FROM draws")
    count = int(draws["n"] or 0)
    latest = f" · {t('latest #{n}', n=int(draws['d']))}" if draws["d"] else ""
    st.caption(t("Database: {name} · {n} draws{latest}", name=DB_PATH.name, n=count, latest=latest))
    st.caption(disclaimer_short())

navigation.run()
