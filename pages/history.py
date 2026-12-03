"""Historical draws: inspect, validate, maintain and analyse."""

from __future__ import annotations

import json
from collections import Counter

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from collectors import official_results
from config import GAME
from services import data_updater
from ui.components import (
    bootstrap_page,
    cards,
    footer,
    money,
    money_input,
    note,
    page_header,
    provenance,
    small,
    status_badge,
    warn,
)
from ui.i18n import division_pattern, error_text, human_date, t
from ui.theme import style


def _filters(df: pd.DataFrame, prefix: str = "filters") -> pd.DataFrame:
    min_draw, max_draw = int(df["draw_number"].min()), int(df["draw_number"].max())
    col_a, col_b = st.columns(2)
    draw_range = col_a.slider(
        t("Draw number range"),
        min_draw,
        max_draw,
        (max(min_draw, max_draw - 99), max_draw),
        key=f"{prefix}_draw_range",
    )
    dates = sorted(df["draw_date"].tolist())
    date_range = col_b.date_input(
        t("Draw dates"),
        value=(pd.to_datetime(dates[0]).date(), pd.to_datetime(dates[-1]).date()),
        min_value=pd.to_datetime(dates[0]).date(),
        max_value=pd.to_datetime(dates[-1]).date(),
        key=f"{prefix}_dates",
    )
    out = df[(df["draw_number"] >= draw_range[0]) & (df["draw_number"] <= draw_range[1])]
    if isinstance(date_range, (list, tuple)) and len(date_range) == 2:
        out = out[
            (out["draw_date"] >= date_range[0].isoformat())
            & (out["draw_date"] <= date_range[1].isoformat())
        ]
    return out


def _frequency_charts(df: pd.DataFrame) -> None:
    mains: Counter = Counter()
    for nums in df["mains"]:
        mains.update(nums)
    pbs = Counter(int(x) for x in df["powerball"])

    tabs = st.tabs(
        [t("Main numbers"), t("Powerball"), t("Odd/even"), t("Low/high"), t("Sums")]
    )
    with tabs[0]:
        numbers = list(range(1, GAME.main_pool + 1))
        counts = [mains.get(n, 0) for n in numbers]
        expected = len(df) * GAME.main_pick / GAME.main_pool
        fig = go.Figure(
            go.Bar(
                x=numbers,
                y=counts,
                marker_color="#7C5CFF",
                hovertemplate=t("Number %{x}: drawn %{y} times") + "<extra></extra>",
            )
        )
        fig.add_hline(
            y=expected,
            line_dash="dot",
            line_color="#FFC24B",
            annotation_text=t("expected {value}", value=f"{expected:.1f}"),
        )
        fig.update_layout(
            title=t("Main-number frequency over {n} draws", n=len(df)),
            xaxis_title=t("Number"),
            yaxis_title=t("Times drawn"),
        )
        st.plotly_chart(style(fig, 340), use_container_width=True)
        small(
            t(
                "The dotted line is the expected count if every number were equally "
                "likely. Wobble around it is normal; it is not a pattern to bet on."
            )
        )
    with tabs[1]:
        numbers = list(range(1, GAME.powerball_pool + 1))
        fig = go.Figure(
            go.Bar(x=numbers, y=[pbs.get(n, 0) for n in numbers], marker_color="#FFC24B")
        )
        fig.update_layout(
            title=t("Powerball frequency"),
            xaxis_title=t("Powerball"),
            yaxis_title=t("Times drawn"),
        )
        st.plotly_chart(style(fig, 320), use_container_width=True)
    with tabs[2]:
        odd_counts = Counter(sum(1 for n in nums if n % 2) for nums in df["mains"])
        labels = list(range(0, GAME.main_pick + 1))
        fig = go.Figure(
            go.Bar(
                x=labels,
                y=[odd_counts.get(k, 0) for k in labels],
                marker_color="#44B8FF",
            )
        )
        fig.update_layout(
            title=t("How many odd numbers appeared per draw"),
            xaxis_title=t("Odd numbers in draw"),
            yaxis_title=t("Draws"),
        )
        st.plotly_chart(style(fig, 320), use_container_width=True)
    with tabs[3]:
        low_counts = Counter(
            sum(1 for n in nums if n <= GAME.main_pool // 2) for nums in df["mains"]
        )
        labels = list(range(0, GAME.main_pick + 1))
        fig = go.Figure(
            go.Bar(
                x=labels,
                y=[low_counts.get(k, 0) for k in labels],
                marker_color="#22D3A6",
            )
        )
        fig.update_layout(
            title=t("Low numbers (1–{max}) per draw", max=GAME.main_pool // 2),
            xaxis_title=t("Low numbers in draw"),
            yaxis_title=t("Draws"),
        )
        st.plotly_chart(style(fig, 320), use_container_width=True)
    with tabs[4]:
        sums = df["mains"].map(sum)
        fig = go.Figure(go.Histogram(x=sums, nbinsx=40, marker_color="#9C86FF"))
        fig.update_layout(
            title=t("Sum of the seven main numbers"),
            xaxis_title=t("Sum"),
            yaxis_title=t("Draws"),
        )
        st.plotly_chart(style(fig, 320), use_container_width=True)


def _integrity(df: pd.DataFrame) -> None:
    issues = []
    if df["dividends_json"].isna().any():
        issues.append(
            t(
                "{n} draws have no prize dividends recorded (returns will read 0).",
                n=int(df["dividends_json"].isna().sum()),
            )
        )
    if df["draw_number"].duplicated().any():
        issues.append(t("Duplicate draw numbers detected."))
    bad = df[df["mains"].map(lambda m: len(m) != GAME.main_pick or len(set(m)) != len(m))]
    if not bad.empty:
        issues.append(t("{n} draws fail the number-integrity check.", n=len(bad)))
    if issues:
        for issue in issues:
            warn(issue)
    else:
        st.success(
            t(
                "All stored draws pass the integrity checks (count, uniqueness, range, "
                "dividends)."
            )
        )


def render() -> None:
    bootstrap_page()
    page_header(
        t("Historical Draws"),
        t(
            "Official results with provenance, dividend breakdowns and frequency "
            "analysis. A failed fetch never overwrites stored data."
        ),
        eyebrow=t("Step 4 · data foundation"),
    )

    df = data_updater.draws_frame()
    if df.empty:
        warn(t("No draws stored. Use Refresh draws below to fetch official results."))
    else:
        latest = df.iloc[0]
        cards(
            [
                {
                    "label": t("Draws stored"),
                    "value": f"{len(df):,}",
                    "sub": f"{df['draw_number'].min()} → {df['draw_number'].max()}",
                },
                {
                    "label": t("Latest draw"),
                    "value": t("Draw {n}", n=latest["draw_number"]),
                    "sub": human_date(latest["draw_date"], weekday=False),
                },
                {
                    "label": t("With dividends"),
                    "value": f"{int(df['dividends_json'].notna().sum()):,}",
                },
                {
                    "label": t("Manual entries"),
                    "value": f"{int(df['is_manual'].sum()):,}",
                },
            ]
        )

    col_a, col_b, col_c = st.columns([1, 1, 2])
    with col_a:
        if st.button(t("Refresh draws"), type="primary", use_container_width=True):
            with st.spinner(t("Fetching official results…")):
                result = data_updater.refresh_draws(max_draws=10)
            if result.get("error"):
                st.error(t("Update failed: {error}", error=error_text(result["error"])))
            else:
                st.success(
                    t(
                        "{records} draws read · {added} added · {updated} refreshed · "
                        "{skipped} unchanged",
                        records=result["records"],
                        added=result["added"],
                        updated=result["updated"],
                        skipped=result["skipped"],
                    )
                )
                if result.get("settled"):
                    st.info(
                        t(
                            "{n} experiments settled automatically.",
                            n=len(result["settled"]),
                        )
                    )
                st.rerun()
    with col_b:
        if st.button(t("Settle experiments"), use_container_width=True):
            from services import experiment_tracker

            settled = experiment_tracker.settle_all_pending()
            st.success(
                t("{n} experiments settled.", n=len(settled))
                if settled
                else t("Nothing to settle.")
            )
    with col_c:
        status = data_updater.update_status()
        if not status.empty:
            latest_status = status.iloc[0]
            st.markdown(
                t(
                    "Last collection: {ts} · {kind} · {status} · {message}",
                    ts=latest_status["ts"],
                    kind=latest_status["kind"],
                    status=status_badge(latest_status["status"]),
                    message=latest_status["message"] or "",
                ),
                unsafe_allow_html=True,
            )

    if df.empty:
        footer()
        return

    tabs = st.tabs(
        [t("Results"), t("Frequency analysis"), t("Add / import / export"), t("Data health")]
    )

    with tabs[0]:
        filtered = _filters(df, prefix="results")
        st.markdown(t("**{n} draws** in range", n=len(filtered)))
        rows = []
        for row in filtered.head(200).to_dict("records"):
            rows.append(
                {
                    t("Draw"): row["draw_number"],
                    t("Date"): human_date(row["draw_date"], weekday=False),
                    t("Numbers"): " ".join(f"{n:02d}" for n in row["mains"]),
                    t("PB"): row["powerball"],
                    t("Jackpot (advertised)"): money(row["jackpot_advertised"]),
                    t("Div 1 paid"): money(row["div1_prize"]) if row["div1_prize"] else "—",
                    t("Source"): row["source"],
                }
            )
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
        if len(filtered) > 200:
            small(t("Showing the most recent 200 rows; narrow the range to see more."))

        with st.expander(t("Dividend detail for the most recent filtered draw")):
            if len(filtered):
                top = filtered.iloc[0]
                dividends = json.loads(top["dividends_json"]) if top["dividends_json"] else []
                if dividends:
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    t("Division"): d.get("division"),
                                    t("Pattern"): division_pattern(d.get("division", 1)),
                                    t("Prize per winner"): money(d.get("prize")),
                                    t("Winners"): d.get("winners"),
                                    t("Pool"): money(d.get("pool")),
                                }
                                for d in dividends
                            ]
                        ),
                        hide_index=True,
                        use_container_width=True,
                    )
                    small(
                        t(
                            "Division 1 shows 0 when the jackpot was not won; the "
                            "advertised jackpot is stored separately because it is an "
                            "estimate, not a payout."
                        )
                    )
                else:
                    small(t("No dividends stored for this draw."))

    with tabs[1]:
        filtered = _filters(df, prefix="analysis")
        _frequency_charts(filtered)

    with tabs[2]:
        st.subheader(t("Backfill historical draws"))
        small(
            t(
                "Walks backwards one Thursday at a time and reads each draw's own page, "
                "which states its draw number and full dividend table. A missing week is "
                "skipped and reported — never inferred."
            )
        )
        col_w, col_btn = st.columns([1, 2])
        weeks = col_w.number_input(t("Weeks to scan"), 1, 260, 52, key="backfill_weeks")
        if col_btn.button(t("Backfill from archive"), use_container_width=True):
            bar = st.progress(0.0, text=t("Starting…"))

            def _progress(step: int, total: int, label: str) -> None:
                bar.progress(
                    min((step + 1) / total, 1.0),
                    text=t("Checking draw date {date} — {i}/{n}", date=label, i=step + 1, n=total),
                )

            result = official_results.backfill_history(int(weeks), progress_cb=_progress)
            bar.empty()
            st.success(
                t(
                    "{added} draws added · {skipped} already present · {errors} unavailable",
                    added=result["added"],
                    skipped=result["skipped"],
                    errors=result["errors"],
                )
            )
            if result["messages"]:
                with st.expander(t("Weeks that could not be read")):
                    for message in result["messages"][:20]:
                        st.text(message)
            st.rerun()

        st.divider()
        st.subheader(t("Manual draw entry / correction"))
        small(
            t(
                "Use this to add a draw an official source could not serve. Existing "
                "draws are never overwritten here; deliberate corrections go through the "
                "audited panel below."
            )
        )
        with st.form("manual_draw", border=True):
            col_a, col_b, col_c = st.columns([0.8, 1, 0.6])
            draw_number = col_a.number_input(
                t("Draw number"), 1, 99999, int(df["draw_number"].max()) + 1
            )
            draw_date = col_b.date_input(t("Draw date"))
            powerball = col_c.number_input(t("Powerball"), 1, GAME.powerball_pool, 1)
            numbers = st.text_input(t("7 main numbers"), placeholder="3 8 14 21 27 31 35")
            jackpot = money_input(
                t("Advertised jackpot (A$)"),
                None,
                min_value=0.0,
                max_value=500_000_000.0,
                key="manual_jackpot",
                allow_empty=True,
                regroup=False,
            )
            if st.form_submit_button(t("Save draw")):
                try:
                    mains = gen_engine_parse(numbers)
                    record = {
                        "draw_number": int(draw_number),
                        "draw_date": draw_date.isoformat(),
                        "mains": mains,
                        "powerball": int(powerball),
                        "jackpot_advertised": jackpot or None,
                        "dividends": [],
                        "source": "Manual entry",
                        "source_url": None,
                        "fetched_at": data_updater.db.utc_now(),
                        "is_manual": 1,
                    }
                    inserted, updated = official_results.store_draw(
                        record, fetch_dividends=True
                    )
                    if inserted:
                        st.success(t("Draw {n} added.", n=draw_number))
                    elif updated:
                        st.success(t("Draw {n} updated.", n=draw_number))
                    else:
                        st.info(t("Draw {n} was already present.", n=draw_number))
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.error(error_text(exc))

        with st.expander(t("Correct an existing draw")):
            small(
                t(
                    "A correction is deliberate and audited: the previous values are "
                    "written into the draw's notes and logged, so nothing is changed "
                    "silently. Use it for a typo or a wrong import, not to make a result "
                    "match a prediction."
                )
            )
            target_draw = st.selectbox(
                t("Draw to correct"),
                df["draw_number"].tolist(),
                key="correct_draw_select",
                format_func=lambda n: t("Draw {n}", n=n),
            )
            existing = df[df["draw_number"] == target_draw].iloc[0]
            col_a, col_b, col_c = st.columns([1.6, 0.6, 1])
            fixed_numbers = col_a.text_input(
                t("Main numbers"),
                value=" ".join(f"{n:02d}" for n in existing["mains"]),
                key="correct_numbers",
            )
            fixed_pb = col_b.number_input(
                t("Powerball"),
                1,
                GAME.powerball_pool,
                int(existing["powerball"]),
                key="correct_pb",
            )
            fixed_date = col_c.date_input(
                t("Draw date"),
                value=pd.to_datetime(existing["draw_date"]).date(),
                key="correct_date",
            )
            reason = st.text_input(t("Reason for the correction"), key="correct_reason")
            confirm = st.checkbox(
                t(
                    "I have checked the official result and want to overwrite the stored "
                    "numbers"
                ),
                key="correct_confirm",
            )
            if st.button(t("Apply correction"), disabled=not confirm):
                try:
                    mains = gen_engine_parse(fixed_numbers)
                    result = official_results.correct_draw(
                        int(target_draw),
                        mains=mains,
                        powerball=int(fixed_pb),
                        draw_date=fixed_date.isoformat(),
                        reason=reason or t("no reason given"),
                    )
                    st.success(
                        t(
                            "Draw {n} corrected. Previous values were: {previous}",
                            n=result["draw_number"],
                            previous=result["previous"],
                        )
                    )
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.error(error_text(exc))

        st.divider()
        col_x, col_y = st.columns(2)
        with col_x:
            st.subheader(t("Export"))
            csv = df.drop(columns=["mains"]).to_csv(index=False).encode("utf-8")
            st.download_button(
                t("Download all draws as CSV"),
                data=csv,
                file_name="powerball_draws.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with col_y:
            st.subheader(t("Import"))
            upload = st.file_uploader(
                t("CSV with draw_number, draw_date, numbers, powerball"), type=["csv"]
            )
            if upload is not None and st.button(t("Import CSV")):
                try:
                    result = data_updater.import_draws_csv(upload)
                    st.success(
                        t(
                            "{added} added · {skipped} already present · {errors} rejected",
                            added=result["added"],
                            skipped=result["skipped"],
                            errors=result["errors"],
                        )
                    )
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.error(error_text(exc))
        note(
            t(
                "Imports never overwrite an existing draw; validation rejects wrong "
                "counts, duplicates and out-of-range numbers before anything is written."
            )
        )

    with tabs[3]:
        _integrity(df)
        missing = int(df["dividends_json"].isna().sum())
        if missing:
            if st.button(
                t("Fill {n} missing dividend table(s)", n=missing), type="primary"
            ):
                with st.spinner(t("Reading official per-draw pages…")):
                    result = official_results.fill_missing_dividends(limit=missing)
                st.success(
                    t(
                        "{filled} filled, {failed} unavailable",
                        filled=result["filled"],
                        failed=result["failed"],
                    )
                )
                if result["errors"]:
                    for message in result["errors"][:10]:
                        st.text(message)
                st.rerun()
        st.markdown(t("**Provenance of the latest draws**"))
        for row in df.head(5).to_dict("records"):
            provenance(row["source"], row["source_url"], row["fetched_at"])
        st.markdown(t("**Recent collection log**"))
        st.dataframe(data_updater.update_status(), hide_index=True, use_container_width=True)

    footer()


def gen_engine_parse(text: str):
    from engine.generator import parse_numbers

    return parse_numbers(text)
