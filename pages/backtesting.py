"""Backtesting: fair, walk-forward comparison of every strategy."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from collectors import prediction_sources
from config import GAME, STRATEGY_ORDER
from engine import backtesting as bt
from services import data_updater
from ui.components import (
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
from ui.i18n import bet_name, strategy_name, strategy_tier, t
from ui.theme import style


def _align(run: bt.StrategyRun, baseline: bt.StrategyRun, field: str) -> tuple[list, list]:
    base_map = {row["draw_number"]: row[field] for row in baseline.per_draw}
    a, b = [], []
    for row in run.per_draw:
        if row["draw_number"] in base_map:
            a.append(row[field])
            b.append(base_map[row["draw_number"]])
    return a, b


def render() -> None:
    bootstrap_page()
    page_header(
        t("Backtesting"),
        t(
            "Every strategy, the same draws, the same stake, no look-ahead. Each "
            "period's numbers were generated from draws that existed before it."
        ),
        eyebrow=t("Step 6 · compare honestly"),
    )

    draws = data_updater.draw_history_dicts()
    if len(draws) < 5:
        warn(t("At least a handful of draws is needed. Refresh historical data first."))
        footer()
        return

    draw_numbers = [d["draw_number"] for d in draws]
    left, right = st.columns([1, 1.1], gap="large")

    with left:
        with st.form("backtest_form", border=True):
            st.markdown(f"**{t('Period')}**")
            window = st.slider(
                t("Last N draws"),
                min_value=3,
                max_value=min(len(draws), 500),
                value=min(52, len(draws)),
            )
            st.markdown(f"**{t('Stake')}**")
            bet_type = st.radio(
                t("Bet type"),
                ["standard", "powerhit"],
                format_func=bet_name,
                horizontal=True,
            )
            ticket_count = st.number_input(
                t("Entries per draw"),
                1,
                20 if bet_type == "powerhit" else 50,
                3 if bet_type == "standard" else 1,
            )
            st.markdown(f"**{t('Strategies')}**")
            chosen = st.multiselect(
                t("Strategies to compare"),
                STRATEGY_ORDER,
                default=[
                    "pure_random",
                    "balanced_random",
                    "historical_frequency",
                    "anti_popularity",
                    "website_blend",
                    "reverse_prediction",
                ],
                format_func=lambda s: f"{strategy_name(s)} ({strategy_tier(s)})",
            )
            base_seed = st.number_input(t("Base seed"), 0, 2**31 - 1, 2026)
            replicates = st.number_input(
                t("Pure-random replicates (baseline spread)"),
                1,
                30,
                10,
                help=t(
                    "How many independent pure-random runs to show the width of 'normal'."
                ),
            )
            submitted = st.form_submit_button(
                t("Run backtest"), type="primary", use_container_width=True
            )

    if submitted:
        selected = list(chosen)
        if "pure_random" not in selected:
            selected = ["pure_random"] + selected
        recs = prediction_sources.recommendations_by_draw()
        with st.spinner(t("Running walk-forward backtest…")):
            runs = bt.run_backtest(
                draws,
                selected,
                ticket_count=int(ticket_count),
                bet_type=bet_type,
                base_seed=int(base_seed),
                start_draw=draw_numbers[-int(window)],
                end_draw=draw_numbers[-1],
                recommendations_by_draw=recs,
            )
            baseline_reps = bt.baseline_replicates(
                draws,
                ticket_count=int(ticket_count),
                bet_type=bet_type,
                base_seed=int(base_seed),
                replicates=int(replicates),
                start_draw=draw_numbers[-int(window)],
                end_draw=draw_numbers[-1],
            )
        st.session_state["backtest"] = {
            "runs": runs,
            "baseline": baseline_reps,
            "window": int(window),
            "bet_type": bet_type,
            "ticket_count": int(ticket_count),
            "chosen": chosen,
        }

    state = st.session_state.get("backtest")
    if not state:
        with right:
            small(
                t(
                    "Choose a period and stake, then run. Strategies that need prediction "
                    "captures (Follow/Blend/Reverse) only cover draws where a capture was "
                    "stored before the draw; the rest are reported as skipped, never "
                    "filled in."
                )
            )
            note(
                t(
                    "Look-ahead protection: for target draw i, the generator only "
                    "receives draws 1…i−1."
                )
            )
        footer()
        return

    runs: dict[str, bt.StrategyRun] = state["runs"]
    baseline_run = runs.get("pure_random")
    summary_rows = []

    for strategy, run in runs.items():
        row = {
            t("Strategy"): strategy,
            t("Tier"): strategy_tier(strategy),
            t("Draws"): run.draws_evaluated,
            t("Skipped"): run.skipped,
            t("Staked"): money(run.cost),
            t("Returned"): money(run.returns),
            t("ROI"): percent(run.roi, 1),
            t("Mean best match"): f"{run.mean_best_matches:.3f}",
            t("PB hit rate"): percent(run.powerball_hit_rate, 1),
            t("Prizes won"): sum(run.division_counts.values()),
            t("Best div"): min(run.division_counts) if run.division_counts else "—",
        }
        if baseline_run and strategy != "pure_random":
            a, b = _align(run, baseline_run, "best_matches")
            cmp_matches = bt.paired_comparison(a, b)
            a_net, b_net = _align(run, baseline_run, "net")
            cmp_net = bt.paired_comparison(a_net, b_net)
            row[t("Δ matches")] = (
                f"{cmp_matches['mean_diff']:+.3f} [{cmp_matches['ci_low']:+.3f}, "
                f"{cmp_matches['ci_high']:+.3f}]"
            )
            row[t("Δ net")] = (
                f"{money(cmp_net['mean_diff'])} "
                f"[{money(cmp_net['ci_low'])}, {money(cmp_net['ci_high'])}]"
            )
            row[t("p (matches)")] = f"{cmp_matches['p_value']:.3f}"
            row[t("Significant?")] = (
                t("yes")
                if cmp_matches["p_value"] < 0.05 and cmp_matches["ci_low"] > 0
                else t("no")
            )
        else:
            row[t("Δ matches")] = "—"
            row[t("Δ net")] = "—"
            row[t("p (matches)")] = "—"
            row[t("Significant?")] = t("baseline")
        summary_rows.append(row)

    st.subheader(t("Results"))
    summary = pd.DataFrame(summary_rows)
    summary[t("Strategy")] = summary[t("Strategy")].map(strategy_name)
    st.dataframe(summary, hide_index=True, use_container_width=True)
    small(
        t(
            "Δ is the paired per-draw difference against pure random on the same draws, "
            "with a 95% bootstrap interval. Significant? requires the interval to "
            "exclude zero and p < 0.05; with a few dozen draws it almost never will, "
            "which is the honest answer."
        )
    )

    labels = [strategy_name(s) for s in runs]
    col_a, col_b = st.columns(2)
    with col_a:
        fig = go.Figure(
            go.Bar(
                x=labels,
                y=[runs[s].roi * 100 for s in runs],
                marker_color=["#44B8FF" if s == "pure_random" else "#7C5CFF" for s in runs],
                text=[f"{runs[s].roi * 100:.1f}%" for s in runs],
                textposition="outside",
            )
        )
        fig.add_hline(y=0, line_dash="dot", line_color="#8B93A7")
        fig.update_layout(title=t("ROI by strategy"), yaxis_title=t("ROI (%)"))
        st.plotly_chart(style(fig, 340), use_container_width=True)
    with col_b:
        base = state["baseline"]
        fig = go.Figure(
            go.Bar(
                x=labels,
                y=[runs[s].mean_best_matches for s in runs],
                marker_color=["#44B8FF" if s == "pure_random" else "#22D3A6" for s in runs],
                text=[f"{runs[s].mean_best_matches:.2f}" for s in runs],
                textposition="outside",
            )
        )
        fig.add_hline(
            y=base["mean_matches_mean"],
            line_dash="dot",
            line_color="#FFC24B",
            annotation_text=t(
                "pure random mean {value}", value=f"{base['mean_matches_mean']:.2f}"
            ),
        )
        fig.update_layout(
            title=t("Mean best-ticket main-number match"),
            yaxis_title=t("Matches (of 7)"),
            yaxis_range=[0, 7],
        )
        st.plotly_chart(style(fig, 340), use_container_width=True)

    cards(
        [
            {
                "label": t("Draws per strategy"),
                "value": f"{baseline_run.draws_evaluated if baseline_run else 0}",
                "sub": t("window of {n} draws", n=state["window"]),
            },
            {
                "label": t("Pure-random ROI spread"),
                "value": f"{percent(base['roi_ci'][0], 1)} … {percent(base['roi_ci'][1], 1)}",
                "sub": t("{n} independent runs, 95% of runs", n=base["replicates"]),
            },
            {
                "label": t("Baseline mean matches"),
                "value": f"{base['mean_matches_mean']:.3f}",
                "sub": t("sd {value} across replicates", value=f"{base['mean_matches_sd']:.3f}"),
            },
            {
                "label": t("Stake per strategy"),
                "value": money(baseline_run.cost if baseline_run else 0, 2),
                "sub": t(
                    "{entries} entries × {bet}",
                    entries=state["ticket_count"],
                    bet=bet_name(state["bet_type"]),
                ),
            },
        ]
    )

    note(
        t(
            "The pure-random ROI spread above is the key calibration: any strategy result "
            "inside it is indistinguishable from luck. Real Powerball ROI is enormously "
            "variable because a single jackpot dominates the total, so even 500 draws "
            "would not pin it down."
        )
    )

    st.subheader(t("Per-draw detail"))
    pick = st.selectbox(
        t("Strategy"), list(runs.keys()), format_func=strategy_name
    )
    run = runs[pick]
    if run.errors:
        warn(t("Errors: {errors}", errors="; ".join(run.errors[:5])))
    if run.per_draw:
        detail = pd.DataFrame(run.per_draw)
        detail["prize"] = detail["prize"].map(lambda v: money(v, 2))
        detail["cost"] = detail["cost"].map(lambda v: money(v, 2))
        detail["net"] = detail["net"].map(lambda v: money(v, 2))
        st.dataframe(
            detail[
                [
                    "draw_number",
                    "draw_date",
                    "cost",
                    "prize",
                    "net",
                    "best_matches",
                    "powerball_hit",
                    "best_division",
                    "seed",
                    "cutoff_draw",
                ]
            ].rename(
                columns={
                    "draw_number": t("Draw"),
                    "draw_date": t("Date"),
                    "cost": t("Cost"),
                    "prize": t("Prize"),
                    "net": t("Net"),
                    "best_matches": t("Best match"),
                    "powerball_hit": t("PB hit"),
                    "best_division": t("Division"),
                    "seed": t("Seed"),
                    "cutoff_draw": t("Cutoff"),
                }
            ),
            hide_index=True,
            use_container_width=True,
        )
        counts = run.division_counts
        if counts:
            st.markdown(t("**Divisions won**"))
            st.dataframe(
                pd.DataFrame(
                    [{t("Division"): d, t("Times"): n} for d, n in sorted(counts.items())]
                ),
                hide_index=True,
                use_container_width=True,
            )
    else:
        small(
            t("No evaluable draws for this strategy.")
            + (f" {run.skip_reason}." if run.skip_reason else "")
        )

    with st.expander(t("Statistical framing used here")):
        st.markdown(
            t(
                "**Paired comparison.** Each draw contributes one difference "
                "(strategy − baseline), so draw-to-draw difficulty cancels out.\n\n"
                "**Bootstrap interval.** 4,000 resamples of the paired differences; no "
                "normality assumed, which matters because prize returns are extremely "
                "skewed.\n\n"
                "**Why a lottery ROI cannot be learned from 50 draws.** Division 1 "
                "carries most of the expected return but arrives roughly once per 134 "
                "million games. Until that happens, the observed ROI is dominated by "
                "Divisions 5–9, and its variance is huge.\n\n"
                "**Sample size is reported everywhere**, and a strategy is never called "
                "superior on the strength of a short run."
            )
        )

    footer()
