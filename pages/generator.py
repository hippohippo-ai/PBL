"""Number generator: reproducible, auditable, with a full environment record."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from collectors import prediction_sources
from config import GAME, PRNG_NAME, STRATEGY_ORDER
from engine import generator as gen_engine
from services import data_updater, experiment_tracker
from ui.components import (
    badge,
    balls,
    bootstrap_page,
    cards,
    footer,
    money,
    note,
    page_header,
    small,
    warn,
)
from ui.i18n import (
    bet_name,
    human_date,
    is_zh,
    strategy_description,
    strategy_name,
    strategy_tier,
    t,
)

WEB_STRATEGIES = ["website_follow", "website_blend", "reverse_prediction"]


def _history_before(target_draw_number: int) -> list[dict]:
    """Only draws strictly before the target: no look-ahead, even retroactively."""
    return [
        d
        for d in data_updater.draw_history_dicts()
        if d["draw_number"] < target_draw_number
    ]


def render() -> None:
    bootstrap_page()
    page_header(
        t("Number Generator"),
        t(
            "Generate a reproducible ticket set. Every run records the seed, the PRNG, "
            "the algorithm version and the exact historical data cutoff used."
        ),
        eyebrow=t("Step 1 · generate"),
    )

    latest = data_updater.latest_draw()
    default_target = data_updater.official.next_draw_number(latest["draw_number"] if latest else None)
    default_date = data_updater.official.next_draw_date(latest["draw_date"] if latest else None)

    left, right = st.columns([1, 1.35], gap="large")

    with left:
        with st.form("generator_form", border=True):
            st.markdown(f"**{t('Ticket setup')}**")
            bet_options = ["standard", "powerhit"]
            bet_type = st.radio(
                t("Bet type"),
                bet_options,
                format_func=bet_name,
                captions=[
                    t("{pick} numbers + 1 Powerball per game", pick=GAME.main_pick),
                    t(
                        "{pick} numbers × all {pool} Powerballs = {games} games per entry",
                        pick=GAME.main_pick,
                        pool=GAME.powerball_pool,
                        games=GAME.powerhit_games,
                    ),
                ],
                key="gen_bet_type",
            )

            max_tickets = 10 if bet_type == "powerhit" else 50
            ticket_count = st.number_input(
                t("Number of entries"),
                min_value=1,
                max_value=max_tickets,
                value=3 if bet_type == "standard" else 1,
                step=1,
                help=t(
                    "Standard: number of games. PowerHit: number of PowerHit entries "
                    "({games} games each).",
                    games=GAME.powerhit_games,
                ),
            )

            st.markdown(f"**{t('Number source')}**")
            use_site = st.toggle(t("Use website recommendations"), value=False, key="gen_use_site")
            if use_site:
                strategy = st.selectbox(
                    t("Recommendation mode"),
                    WEB_STRATEGIES,
                    format_func=lambda s: f"{strategy_name(s)} — {strategy_description(s)}",
                )
            else:
                strategy = st.selectbox(
                    t("Strategy"),
                    STRATEGY_ORDER,
                    format_func=lambda s: f"{strategy_name(s)} — {strategy_tier(s)}",
                )

            st.markdown(f"**{t('Seed')}**")
            auto = st.toggle(
                t("Auto seed"),
                value=True,
                key="gen_auto_seed",
                help=t(
                    "Uses OS entropy, not the clock. The seed actually used is always recorded."
                ),
            )
            seed_text = ""
            if not auto:
                seed_text = st.text_input(
                    t("Seed (integer or text)"),
                    value="20261202",
                    help=t(
                        "The same seed only reproduces the same numbers with the same "
                        "strategy, version, entry count and data cutoff."
                    ),
                )

            st.markdown(f"**{t('Target draw')}**")
            target_draw = st.number_input(
                t("Draw number"), min_value=1, value=int(default_target), step=1
            )
            target_date = st.date_input(t("Draw date"), value=default_date)

            submitted = st.form_submit_button(
                t("Generate numbers"), type="primary", use_container_width=True
            )

        if strategy in WEB_STRATEGIES and not prediction_sources.latest_recommendations():
            warn(
                t(
                    "No prediction captures stored yet. Collect them on the Prediction "
                    "Sources page, or add one manually there."
                )
            )

        if submitted:
            history = _history_before(int(target_draw))
            recommendations = []
            if strategy in WEB_STRATEGIES:
                recommendations = prediction_sources.latest_recommendations()
            try:
                result = gen_engine.generate(
                    strategy=strategy,
                    ticket_count=int(ticket_count),
                    bet_type=bet_type,
                    seed=None if auto else seed_text,
                    history=history,
                    recommendations=recommendations,
                )
                st.session_state["last_generation"] = {
                    "result": result,
                    "target_draw": int(target_draw),
                    "target_date": target_date.isoformat(),
                }
            except Exception as exc:  # noqa: BLE001 - shown to the user
                st.session_state.pop("last_generation", None)
                st.error(t("Generation failed: {error}", error=exc))

    with right:
        state = st.session_state.get("last_generation")
        if not state:
            small(
                t(
                    "Generated tickets appear here. Nothing is saved until you press "
                    "Save as experiment, and a saved record cannot be edited afterwards."
                )
            )
            footer()
            return

        result = state["result"]
        st.markdown(
            f"**{strategy_name(result.strategy)}** {badge(strategy_tier(result.strategy))} &nbsp; "
            + t(
                "{bet} · {entries} entries · {games} games",
                bet=bet_name(result.bet_type),
                entries=result.ticket_count,
                games=result.games_count,
            ),
            unsafe_allow_html=True,
        )

        cards(
            [
                {
                    "label": t("Total cost"),
                    "value": money(result.cost, 2),
                    "sub": t("{games} × {price}", games=result.games_count,
                             price=money(GAME.price_per_game, 2)),
                },
                {
                    "label": t("Seed"),
                    "value": str(result.seed_text)[:18],
                    "sub": t("normalised: {value}", value=result.seed_int),
                },
                {
                    "label": t("Data cutoff"),
                    "value": t("Draw {n}", n=result.hist_cutoff_draw)
                    if result.hist_cutoff_draw
                    else t("none"),
                    "sub": t("{n} draws visible", n=result.hist_snapshot.get("draws", 0)),
                },
            ]
        )

        for warning in result.warnings:
            warn(t(warning))

        st.markdown(f"**{t('Generated tickets')}**")
        html_rows = []
        for index, game in enumerate(result.games, start=1):
            entry = (
                f"E{game['entry_index'] + 1} · " if "entry_index" in game else ""
            )
            html_rows.append(
                f'<div style="display:flex;align-items:center;gap:.6rem;padding:.18rem 0">'
                f'<span class="pb-small" style="width:6rem">{entry}{t("Game {n}", n=index)}</span>'
                f"{balls(game['mains'], game['powerball'])}</div>"
            )
        st.markdown("".join(html_rows), unsafe_allow_html=True)

        with st.expander(t("Full environment record (what makes this reproducible)")):
            env = pd.DataFrame(
                [
                    (t("Seed (as entered)"), result.seed_text),
                    (t("Seed (normalised 64-bit)"), str(result.seed_int)),
                    (t("PRNG"), f"{result.prng}"),
                    (t("Algorithm"), result.algorithm),
                    (t("Algorithm version"), result.algorithm_version),
                    (t("Strategy"), f"{strategy_name(result.strategy)} ({result.strategy})"),
                    (t("Bet type"), bet_name(result.bet_type)),
                    (t("Entries / games"), f"{result.ticket_count} / {result.games_count}"),
                    (t("Historical data cutoff"), t("Draw {n}", n=result.hist_cutoff_draw)),
                    (t("Cutoff hash (sha256-16)"), result.hist_cutoff_hash),
                    (t("Price per game"), money(GAME.price_per_game, 3)),
                    (t("Generated at (UTC)"), result.created_at),
                ],
                columns=[t("Field"), t("Value")],
            )
            st.dataframe(env, hide_index=True, use_container_width=True)
            st.caption(t("Parameters") + ": " + json.dumps(result.params, sort_keys=True, default=str))
            if result.recommendations:
                st.caption(
                    t("Recommendations used")
                    + ": "
                    + ", ".join(
                        f"{r.get('source_name')} ({r.get('fetched_at')})"
                        for r in result.recommendations
                    )
                )
            st.caption(
                t(
                    "Reproducing these numbers also requires the recorded draw history. "
                    "The cutoff hash lets you detect a different dataset."
                )
            )

        csv = pd.DataFrame(
            [
                {
                    "experiment_target_draw": state["target_draw"],
                    "strategy": result.strategy,
                    "bet_type": result.bet_type,
                    "seed": result.seed_text,
                    "algorithm_version": result.algorithm_version,
                    "game": i,
                    "numbers": " ".join(f"{n:02d}" for n in game["mains"]),
                    "powerball": game["powerball"],
                }
                for i, game in enumerate(result.games, start=1)
            ]
        ).to_csv(index=False)

        col_a, col_b = st.columns(2)
        with col_a:
            st.download_button(
                t("Export CSV"),
                data=csv,
                file_name=f"powerball_{result.strategy}_{state['target_draw']}.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with col_b:
            with st.popover(t("Copy as text")):
                st.code(
                    "\n".join(
                        " ".join(f"{n:02d}" for n in g["mains"]) + f"  PB {g['powerball']:02d}"
                        for g in result.games
                    ),
                    language=None,
                )

        st.divider()
        st.markdown(f"**{t('Save this generation')}**")
        notes = st.text_input(
            t("Note (optional)"), key="gen_notes", placeholder=t("why this set?")
        )
        if st.button(t("Save as experiment"), type="primary", use_container_width=True):
            try:
                experiment_id = experiment_tracker.save_experiment(
                    result, state["target_draw"], state["target_date"], notes or None
                )
                st.success(
                    t(
                        "Saved as {id} for draw {draw}. The tickets, seed and environment "
                        "are now immutable.",
                        id=experiment_id,
                        draw=state["target_draw"],
                    )
                )
                st.session_state.pop("last_generation", None)
                st.session_state["last_saved_id"] = experiment_id
            except Exception as exc:  # noqa: BLE001
                st.error(t("Could not save: {error}", error=exc))

        note(
            t(
                "Tickets are written before the draw and locked afterwards. That ordering "
                "is the entire point of the tracker: a prediction you can edit after the "
                "result is worthless."
            )
        )

    footer()
