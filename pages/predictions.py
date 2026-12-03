"""Prediction sources: capture, compare, and turn recommendations into tickets."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from collectors import prediction_sources as sources
from config import GAME, PREDICTION_SOURCES
from engine import generator as gen_engine
from engine.strategies import blend_weights, overlap_matrix, recommendation_counts, reverse_weights
from services import data_updater
from ui.components import (
    balls,
    bootstrap_page,
    footer,
    note,
    page_header,
    small,
    status_badge,
    warn,
)
from ui.i18n import error_text, strategy_description, strategy_name, t
from ui.theme import style

MODES = ["website_follow", "website_blend", "reverse_prediction"]


def _collect(target_draw: int) -> None:
    with st.spinner(t("Reading public prediction pages (robots.txt checked, one request each)…")):
        results = sources.collect_all(target_draw)
    st.session_state["prediction_collect_results"] = results


def render() -> None:
    bootstrap_page()
    page_header(
        t("Prediction Sources"),
        t(
            "What public prediction sites publish, captured with its source, URL and "
            "timestamp. Follow, Blend and Reverse are comparison strategies — none of "
            "them changes your odds."
        ),
        eyebrow=t("Step 3 · recommendations"),
    )

    latest = data_updater.latest_draw()
    target = data_updater.official.next_draw_number(latest["draw_number"] if latest else None)

    top_left, top_right = st.columns([1, 2])
    with top_left:
        st.markdown(t("**Target draw:** {n}", n=target))
        if st.button(
            t("Collect from all sources"), type="primary", use_container_width=True
        ):
            _collect(target)
    with top_right:
        registered = pd.DataFrame(
            [
                {
                    t("Source"): s["name"],
                    t("Kind"): t(s["kind"]),
                    t("Page"): s["url"],
                }
                for s in PREDICTION_SOURCES
            ]
        )
        st.dataframe(registered, hide_index=True, use_container_width=True)
        small(
            t(
                "Only sites that publish a machine-readable number list are used. Each "
                "fetch checks robots.txt first and makes a single request; nothing is "
                "bypassed."
            )
        )

    attempts = st.session_state.get("prediction_collect_results")
    if attempts:
        st.markdown(t("**Last collection run**"))
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        t("Source"): a["name"],
                        t("Status"): t(a["status"]),
                        t("Numbers"): " ".join(f"{n:02d}" for n in (a.get("mains") or [])),
                        t("Error"): a.get("error") or "",
                    }
                    for a in attempts
                ]
            ),
            hide_index=True,
            use_container_width=True,
        )
        if any(a["status"] == "error" for a in attempts):
            warn(
                t(
                    "Some sources could not be read this time. Their previous captures "
                    "were kept; no numbers were invented to fill the gap. Add a set "
                    "manually below if a site is unreachable."
                )
            )

    recommendations = sources.latest_recommendations()
    st.divider()

    if not recommendations:
        warn(
            t(
                "No recommendations stored yet. Collect them above, or enter one manually."
            )
        )
    else:
        st.subheader(t("Captured recommendations"))
        for rec in recommendations:
            cols = st.columns([1.1, 2.4, 0.7, 1.4, 0.8])
            cols[0].markdown(f"**{rec['source_name']}**")
            with cols[1]:
                st.markdown(
                    balls(rec["mains"], rec["powerball"], small=True),
                    unsafe_allow_html=True,
                )
            cols[2].markdown(
                t("PB {n}", n=rec["powerball"]) if rec["powerball"] else t("PB —")
            )
            cols[3].markdown(
                f'<span class="pb-small">{rec["fetched_at"]}</span>', unsafe_allow_html=True
            )
            cols[4].markdown(
                status_badge("manual" if rec["is_manual"] else "stored"),
                unsafe_allow_html=True,
            )
        small(
            t(
                "Every capture stores the extraction method and a page excerpt, so you "
                "can audit exactly what was taken from each site."
            )
        )

        st.subheader(t("Consensus across sources"))
        counts = recommendation_counts(recommendations)
        numbers = list(range(1, GAME.main_pool + 1))
        fig = go.Figure(
            go.Bar(
                x=numbers,
                y=[counts.get(n, 0) for n in numbers],
                marker_color=["#7C5CFF" if counts.get(n) else "#2A3242" for n in numbers],
                hovertemplate=t("Number %{x}: recommended by %{y} sources") + "<extra></extra>",
            )
        )
        fig.update_layout(
            title=t("How many sources recommend each number"),
            xaxis_title=t("Main number"),
            yaxis_title=t("Sources"),
            bargap=0.15,
        )
        st.plotly_chart(style(fig, 320), use_container_width=True)

        if len(recommendations) >= 2:
            st.subheader(t("Overlap between sources"))
            matrix = overlap_matrix(recommendations)
            labels = [r["source_name"] for r in recommendations]
            heat = go.Figure(
                go.Heatmap(
                    z=matrix,
                    x=labels,
                    y=labels,
                    colorscale="Purples",
                    text=matrix,
                    texttemplate="%{text}",
                    showscale=False,
                )
            )
            heat.update_layout(title=t("Shared main numbers between each pair of sources"))
            st.plotly_chart(style(heat, 320), use_container_width=True)
            small(
                t(
                    "High overlap means the sites are measuring the same recent draws, "
                    "not independently agreeing on what will happen next."
                )
            )

        st.subheader(t("Follow / Blend / Reverse compared"))
        preview_seed = st.number_input(
            t("Preview seed (same seed for all three, so only the strategy differs)"),
            0,
            2**31 - 1,
            20261202,
            key="pred_preview_seed",
        )
        columns = st.columns(3)
        for column, slug in zip(columns, MODES):
            with column:
                st.markdown(f"**{strategy_name(slug)}**")
                small(strategy_description(slug))
                try:
                    result = gen_engine.generate(
                        strategy=slug,
                        ticket_count=2,
                        bet_type="standard",
                        seed=int(preview_seed),
                        history=data_updater.draw_history_dicts(),
                        recommendations=recommendations,
                    )
                    for game in result.games:
                        st.markdown(
                            balls(game["mains"], game["powerball"], small=True),
                            unsafe_allow_html=True,
                        )
                except Exception as exc:  # noqa: BLE001
                    st.error(error_text(exc))

        note(
            t(
                "All three produce tickets with exactly the same probability of winning, "
                "because the draw does not look at what anyone recommended. Reverse can "
                "only change how many other winners you might share a pari-mutuel prize "
                "with."
            )
        )

        with st.expander(t("Recommended-number weights used by each mode")):
            blend = blend_weights(recommendations)
            reverse = reverse_weights(recommendations)
            weights = pd.DataFrame(
                {
                    t("Number"): range(1, GAME.main_pool + 1),
                    t("Sources"): [counts.get(n, 0) for n in range(1, GAME.main_pool + 1)],
                    t("Blend weight"): blend,
                    t("Reverse weight"): reverse,
                }
            )
            st.dataframe(weights, hide_index=True, use_container_width=True)

    st.divider()
    st.subheader(t("Add a recommendation manually"))
    small(
        t(
            "Use this when a site cannot be parsed or is unreachable. Manual entries are "
            "stored with manual provenance and an explicit timestamp."
        )
    )
    with st.form("manual_recommendation", border=True):
        col_a, col_b, col_c = st.columns([1.4, 1.4, 0.6])
        source_name = col_a.text_input(t("Source name"), value=t("Manual entry"))
        numbers_text = col_b.text_input(
            t("7 main numbers"), placeholder="3 8 14 21 27 31 35"
        )
        powerball = col_c.number_input(t("PB"), 0, GAME.powerball_pool, 0)
        draw_number = st.number_input(t("Target draw number"), 1, value=int(target))
        notes = st.text_input(
            t("Note"), placeholder=t("e.g. published in a video description")
        )
        if st.form_submit_button(t("Save recommendation")):
            try:
                mains = gen_engine.parse_numbers(numbers_text)
                sources.add_manual(
                    source_name,
                    mains,
                    int(powerball) or None,
                    int(draw_number),
                    notes or None,
                )
                st.success(t("Recommendation stored."))
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(error_text(exc))

    footer()
