"""Experiment tracker and the strategy leaderboard."""

from __future__ import annotations

import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import STRATEGY_ORDER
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
    percent,
    small,
    warn,
)
from ui.i18n import (
    bet_name,
    division_label,
    error_text,
    strategy_name,
    strategy_tier,
    t,
)
from ui.theme import style


def _leaderboard() -> None:
    stats = experiment_tracker.strategy_stats()
    if stats.empty:
        small(
            t("No settled experiments yet. The leaderboard fills in as draws are recorded.")
        )
        return

    baseline = stats[stats["strategy"] == "pure_random"]
    baseline_matches = (
        float(baseline["mean_best_matches"].iloc[0]) if not baseline.empty else None
    )

    rows = []
    for row in stats.to_dict("records"):
        delta = 0.0
        if baseline_matches is not None and row["strategy"] != "pure_random":
            delta = row["mean_best_matches"] - baseline_matches
        rows.append(
            {
                t("Strategy"): str(row["strategy"]),
                t("Bet"): row["bet_type"],
                t("Experiments"): row["experiments"],
                t("Tickets"): row["tickets"],
                t("Staked"): money(row["cost"]),
                t("Returned"): money(row["returns"]),
                t("Net"): money(row["net"]),
                t("ROI"): percent(row["roi"], 1),
                t("Mean best match"): f"{row['mean_best_matches']:.2f}",
                t("vs baseline"): f"{delta:+.2f}" if row["strategy"] != "pure_random" else "—",
                t("Any prize"): percent(row["any_prize_rate"], 1),
                t("95% CI"): f"{percent(row['any_prize_ci_low'], 1)} – "
                f"{percent(row['any_prize_ci_high'], 1)}",
                t("Sample"): row["sample_warning"] or t("ok"),
            }
        )

    display = pd.DataFrame(rows)
    display[t("Strategy")] = display[t("Strategy")].map(strategy_name)
    display[t("Bet")] = display[t("Bet")].map(bet_name)
    st.dataframe(display, hide_index=True, use_container_width=True)

    labels = [strategy_name(r["strategy"]) for r in stats.to_dict("records")]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=labels,
            y=[float(r["mean_best_matches"]) for r in rows],
            marker_color=[
                "#44B8FF" if r["strategy"] == "pure_random" else "#7C5CFF"
                for r in stats.to_dict("records")
            ],
            text=[row[t("Mean best match")] for row in rows],
            textposition="outside",
        )
    )
    if baseline_matches is not None:
        fig.add_hline(
            y=baseline_matches,
            line_dash="dot",
            line_color="#FFC24B",
            annotation_text=t("pure-random baseline"),
        )
    fig.update_layout(
        title=t("Mean best-ticket main-number match by strategy"),
        yaxis_title=t("Matches (of 7)"),
    )
    st.plotly_chart(style(fig, 340), use_container_width=True)

    warn(
        t(
            "A leaderboard position is not evidence of skill. With small samples the "
            "interval around each strategy overlaps the baseline almost completely; that "
            "is the expected result when every combination is equally likely."
        )
    )


def _detail(experiment_id: str) -> None:
    detail = experiment_tracker.experiment_detail(experiment_id)
    if detail is None:
        st.error(t("Experiment not found."))
        return

    st.markdown(
        f"**{detail['experiment_id']}** &nbsp; {strategy_name(detail['strategy'])} "
        f"{badge(strategy_tier(detail['strategy']))}",
        unsafe_allow_html=True,
    )

    cards(
        [
            {
                "label": t("Target draw"),
                "value": t("Draw {n}", n=detail["target_draw_number"]),
                "sub": detail["target_draw_date"] or "",
            },
            {
                "label": t("Entries / games"),
                "value": f"{detail['ticket_count']} / {detail['games_count']}",
            },
            {"label": t("Cost"), "value": money(detail["cost"], 2)},
            {"label": t("Status"), "value": t(detail["status"])},
        ]
    )

    environment = pd.DataFrame(
        [
            (t("Seed"), detail["seed"]),
            (t("Normalised seed"), detail["seed_int"]),
            (t("PRNG"), detail["prng"]),
            (t("Algorithm"), detail["algorithm"]),
            (t("Version"), detail["algorithm_version"]),
            (t("Historical cutoff"), t("Draw {n}", n=detail["hist_cutoff_draw"])),
            (t("Cutoff hash"), detail["hist_cutoff_hash"]),
            (t("Created (UTC)"), detail["created_at"]),
        ],
        columns=[t("Field"), t("Value")],
    )
    st.dataframe(environment, hide_index=True, use_container_width=True)

    from database import db

    draw = db.query_one(
        "SELECT * FROM draws WHERE draw_number = ?", (detail["target_draw_number"],)
    )
    winning_mains = None
    winning_pb = None
    if draw is not None:
        winning_mains = json.loads(draw["mains_json"])
        winning_pb = draw["powerball"]
        st.markdown(t("**Winning numbers**"))
        st.markdown(balls(winning_mains, winning_pb), unsafe_allow_html=True)

    result = detail.get("result")
    if result:
        cards(
            [
                {
                    "label": t("Best ticket matches"),
                    "value": t("{n} / 7", n=result["best_matches"]),
                    "sub": t("Powerball matched")
                    if result["best_powerball"]
                    else t("Powerball missed"),
                },
                {
                    "label": t("Best division"),
                    "value": division_label(result["best_division"]),
                },
                {"label": t("Prize"), "value": money(result["prize_total"], 2)},
                {
                    "label": t("Net"),
                    "value": money(result["net_profit"], 2),
                    "tone": "pos" if result["net_profit"] >= 0 else "neg",
                },
            ]
        )

    st.markdown(t("**Generated tickets**"))
    tickets = (result or {}).get("tickets") or [
        {"mains": g["mains"], "powerball": g["powerball"]}
        for g in (detail.get("numbers") or [])
    ]
    for ticket in tickets[:60]:
        suffix = ticket.get("division_label") or ""
        if ticket.get("division"):
            suffix = t("Div {d}", d=ticket["division"])
        prize = f" · {money(ticket['prize'], 2)}" if ticket.get("prize") else ""
        st.markdown(
            balls(ticket["mains"], ticket["powerball"], winning_mains, winning_pb, small=True)
            + f'<span class="pb-small"> {suffix}{prize}</span>',
            unsafe_allow_html=True,
        )
    if len(tickets) > 60:
        small(t("+ {n} more tickets", n=len(tickets) - 60))

    with st.expander(t("Full stored record (JSON)")):
        st.json(
            {
                "parameters": detail.get("params"),
                "recommendations": detail.get("recommendations"),
                "history_snapshot": detail.get("hist_snapshot"),
                "numbers": detail.get("numbers"),
            }
        )
    note(
        t(
            "This record cannot be edited: the database rejects changes to its numbers, "
            "seed, strategy or target draw."
        )
    )


def render() -> None:
    bootstrap_page()
    page_header(
        t("Experiment Tracker"),
        t(
            "Every generated set, frozen before its draw and settled against the real "
            "result. This is the long-run evidence base for the strategy leaderboard."
        ),
        eyebrow=t("Step 5 · measure, don't promise"),
    )

    balance = experiment_tracker.lifetime_totals()
    cards(
        [
            {"label": t("Experiments"), "value": f"{balance['experiments']:,}"},
            {"label": t("Total staked"), "value": money(balance["cost"])},
            {"label": t("Total returned"), "value": money(balance["returns"])},
            {
                "label": t("Net / ROI"),
                "value": f"{money(balance['net'])} · {percent(balance['roi'], 1)}",
                "tone": "pos" if balance["net"] >= 0 else "neg",
            },
        ]
    )

    col_a, col_b = st.columns([1, 3])
    with col_a:
        if st.button(t("Settle open experiments"), type="primary", use_container_width=True):
            settled = experiment_tracker.settle_all_pending()
            st.success(
                t("{n} settled.", n=len(settled)) if settled else t("Nothing to settle yet.")
            )
            st.rerun()
    with col_b:
        small(
            t(
                "An experiment settles automatically once its target draw is stored. "
                "Until then it stays open — it is never retro-filled."
            )
        )

    tabs = st.tabs(
        [t("Strategy leaderboard"), t("Experiment log"), t("Seeds"), t("Inspect one")]
    )

    with tabs[0]:
        _leaderboard()

    with tabs[1]:
        frame = experiment_tracker.experiments_frame()
        if frame.empty:
            small(t("No experiments yet."))
        else:
            strategies = ["All"] + [
                s for s in STRATEGY_ORDER if s in set(frame["strategy"].unique())
            ]
            chosen = st.selectbox(
                t("Filter by strategy"),
                strategies,
                format_func=lambda s: t("All") if s == "All" else strategy_name(s),
            )
            view = frame if chosen == "All" else frame[frame["strategy"] == chosen]
            display = view[
                [
                    "experiment_id",
                    "created_at",
                    "target_draw_number",
                    "strategy",
                    "bet_type",
                    "ticket_count",
                    "games_count",
                    "cost",
                    "best_matches",
                    "best_division",
                    "prize_total",
                    "net_profit",
                    "seed",
                    "status",
                ]
            ].rename(
                columns={
                    "experiment_id": t("Experiment"),
                    "created_at": t("Created"),
                    "target_draw_number": t("Draw"),
                    "strategy": t("Strategy"),
                    "bet_type": t("Bet"),
                    "ticket_count": t("Entries"),
                    "games_count": t("Games"),
                    "cost": t("Cost"),
                    "best_matches": t("Best match"),
                    "best_division": t("Division"),
                    "prize_total": t("Prize"),
                    "net_profit": t("Net"),
                    "seed": t("Seed"),
                    "status": t("Status"),
                }
            )
            display[t("Strategy")] = display[t("Strategy")].map(strategy_name)
            display[t("Bet")] = display[t("Bet")].map(bet_name)
            st.dataframe(display, hide_index=True, use_container_width=True)
            st.download_button(
                t("Export experiment log (CSV)"),
                display.to_csv(index=False).encode(),
                file_name="powerball_experiments.csv",
                mime="text/csv",
            )

    with tabs[2]:
        seeds = experiment_tracker.seed_stats()
        if seeds.empty:
            small(
                t(
                    "Seed performance appears once experiments settle. A seed is only one "
                    "part of the reproduction environment."
                )
            )
        else:
            renamed = seeds.rename(
                columns={
                    "seed": t("Seed"),
                    "strategy": t("Strategy"),
                    "experiments": t("Experiments"),
                    "cost": t("Staked"),
                    "returns": t("Returned"),
                    "net": t("Net"),
                    "roi": t("ROI"),
                    "mean_matches": t("Mean best match"),
                }
            )
            renamed[t("Strategy")] = renamed[t("Strategy")].map(strategy_name)
            st.dataframe(renamed, hide_index=True, use_container_width=True)
            warn(
                t(
                    "Seeds are not lucky or unlucky. Differences between seeds are pure "
                    "sampling noise, which is exactly why the seed is recorded rather "
                    "than judged."
                )
            )

    with tabs[3]:
        frame = experiment_tracker.experiments_frame(limit=200)
        if frame.empty:
            small(t("No experiments to inspect."))
        else:
            choice = st.selectbox(
                t("Experiment"),
                frame["experiment_id"].tolist(),
                format_func=lambda e: t(
                    "{id} · draw {draw}",
                    id=e,
                    draw=int(
                        frame.loc[frame["experiment_id"] == e, "target_draw_number"].iloc[0]
                    ),
                ),
            )
            _detail(choice)

    footer()
