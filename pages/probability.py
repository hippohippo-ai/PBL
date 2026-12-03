"""Probability, cost, expected value, jackpot sensitivity and Monte Carlo."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import GAME, PRIZE_MODEL_NOTE
from engine import matching
from engine.expected_value import ExpectedValueEngine
from engine.monte_carlo import MonteCarloEngine
from engine.probability import ProbabilityEngine
from services import data_updater
from ui.components import (
    bootstrap_page,
    cards,
    footer,
    money,
    money_input,
    note,
    page_header,
    percent,
    small,
    warn,
)
from ui.i18n import bet_name, division_pattern, human_date, t
from ui.theme import style

PROB = ProbabilityEngine()


def _prize_context() -> tuple[
    dict[int, float], dict[int, matching.Dividend], str | None, float | None, float | None
]:
    advertised = data_updater.next_jackpot()
    next_amount = (
        float(advertised["jackpot"])
        if advertised and advertised.get("jackpot")
        else None
    )
    latest = data_updater.latest_draw()
    if latest is None:
        return {}, {}, None, None, next_amount
    prizes = matching.prize_map(latest)
    dividends = matching.dividend_map(latest)
    label = t(
        "Draw {n} ({date})",
        n=latest["draw_number"],
        date=human_date(latest["draw_date"], weekday=False),
    )
    return prizes, dividends, label, prizes.get(1), next_amount


def _default_jackpot(observed_jackpot: float | None, next_jackpot: float | None) -> float:
    return next_jackpot or observed_jackpot or 20_000_000.0


def _structure_tab() -> None:
    st.subheader(t("Prize divisions and exact odds"))
    rows = []
    for d in PROB.divisions():
        rows.append(
            {
                t("Division"): d.division,
                t("Requires"): division_pattern(d.division),
                t("Winning combinations"): f"{d.combinations:,}",
                t("Probability"): f"{d.probability:.3e}",
                t("Odds (1 in)"): f"{d.one_in:,.0f}",
                t("Share of all outcomes"): f"{d.probability * 100:.6f}%",
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

    cards(
        [
            {
                "label": t("Total outcome space"),
                "value": f"{PROB.total:,}",
                "sub": f"C({GAME.main_pool},{GAME.main_pick}) × {GAME.powerball_pool}",
            },
            {
                "label": t("Division 1 odds"),
                "value": t("1 in {odds}", odds=f"{PROB.division_for(1).one_in:,.0f}"),
                "tone": "amber",
            },
            {
                "label": t("Any prize (1 game)"),
                "value": t("1 in {odds}", odds=f"{PROB.single_game_prize_one_in():,.2f}"),
                "sub": percent(PROB.single_game_prize_probability(), 4),
            },
            {
                "label": t("Cost per game"),
                "value": money(GAME.price_per_game, 2),
                "sub": t("The Lott advertised price"),
            },
        ]
    )

    note(
        t(
            "Combinations are counted with C(7,k)·C(28,7−k) for the main numbers (×1 "
            "when the Powerball is matched, ×19 when it is not). These are exact "
            "counts, not estimates from history."
        )
    )

    fig = go.Figure(
        go.Bar(
            x=[f"Div {d.division}" for d in PROB.divisions()],
            y=[d.probability for d in PROB.divisions()],
            text=[f"1 in {d.one_in:,.0f}" for d in PROB.divisions()],
            textposition="outside",
            marker_color="#7C5CFF",
        )
    )
    fig.update_layout(
        title=t("Probability of each division (single game, log scale)"),
        yaxis_type="log",
        yaxis_title=t("Probability"),
    )
    st.plotly_chart(style(fig, 380), use_container_width=True)


def _multi_ticket_tab() -> None:
    st.subheader(t("Multiple games and bet types"))
    games = st.slider(t("Standard games"), 1, 200, 10, key="multi_games")
    info = PROB.multi_game_at_least_one_prize(games)
    cards(
        [
            {
                "label": t("{games} games — at least one prize", games=games),
                "value": percent(info["at_least_one_prize"], 4),
                "sub": t("1 in {odds}", odds=f"{1 / info['at_least_one_prize']:,.1f}"),
            },
            {
                "label": t("Expected winning games"),
                "value": f"{info['expected_prizes']:.4f}",
            },
            {
                "label": t("{games} games — Division 1", games=games),
                "value": t("1 in {odds}", odds=f"{PROB.total / games:,.0f}"),
            },
            {
                "label": t("Total cost"),
                "value": money(games * GAME.price_per_game, 2),
            },
        ]
    )
    small(
        t(
            "Independent-games approximation: exact when games are drawn with "
            "replacement. Saved tickets are distinct, so the any-prize probability is "
            "approximate; expected prize counts remain exact by linearity."
        )
    )

    st.markdown(f"### {t('Same budget: Standard vs PowerHit')}")
    budget = st.number_input(
        t("Budget (A$)"),
        min_value=1.0,
        value=float(round(GAME.powerhit_price * 2, 2)),
        step=5.0,
        key="budget_compare",
    )
    comparison = PROB.compare_bet_types(budget)
    standard_div1 = comparison["standard_div1_probability"]
    powerhit_div1 = comparison["powerhit_div1_probability"]
    table = pd.DataFrame(
        [
            {
                t("Bet type"): bet_name("standard"),
                t("Games"): comparison["standard_games"],
                t("Cost"): money(comparison["standard_cost"], 2),
                t("Chance of any prize"): percent(
                    comparison["standard_at_least_one_prize"], 4
                ),
                t("Chance of Division 1"): t("1 in {odds}", odds=f"{1 / standard_div1:,.0f}")
                if standard_div1
                else "—",
            },
            {
                t("Bet type"): bet_name("powerhit"),
                t("Games"): comparison["powerhit_games"],
                t("Cost"): money(comparison["powerhit_cost"], 2),
                t("Chance of any prize"): percent(
                    comparison["powerhit_at_least_one_prize"], 4
                ),
                t("Chance of Division 1"): t("1 in {odds}", odds=f"{1 / powerhit_div1:,.0f}")
                if powerhit_div1
                else "—",
            },
        ]
    )
    st.dataframe(table, hide_index=True, use_container_width=True)

    note(
        t(
            "A PowerHit is simply 20 games sharing one set of 7 main numbers, one per "
            "possible Powerball, so the Powerball is guaranteed. Division 1 odds per "
            "entry are exactly 20× a single game because 20 combinations are covered — "
            "and it costs 20× as much. All 20 games match the same main numbers, so one "
            "entry can win several divisions at once: at 5 matches it takes Div 5 (the "
            "Powerball game) plus 19× Div 7; at 7 matches Div 1 plus 19× Div 2."
        )
    )

    dist = PROB.powerhit_division_probabilities()
    counts = PROB.powerhit_expected_counts()
    rows = []
    for division in range(1, 10):
        p = dist.get(division, 0.0)
        rows.append(
            {
                t("Division"): division,
                t("Pattern"): division_pattern(division),
                t("Chance per entry"): f"{p:.4e}" if p else "—",
                t("Odds (1 in)"): f"{1 / p:,.0f}" if p else "—",
                t("Expected winning games"): f"{counts.get(division, 0.0):.4f}",
            }
        )
    st.markdown(
        t(
            "**PowerHit per entry** — chance of winning in a division, and how many of "
            "the 20 games pay on average:"
        )
    )
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    small(
        t(
            "Any-prize chance per PowerHit entry: {chance} (1 in {odds}) — it needs at "
            "least two matching main numbers. The 20 games still win {prizes} prizes on "
            "average, the same expected prize count as 20 independent games.",
            chance=percent(PROB.powerhit_prize_probability(), 3),
            odds=f"{1 / PROB.powerhit_prize_probability():,.1f}",
            prizes=f"{sum(counts.values()):.4f}",
        )
    )


def _ev_tab() -> None:
    st.subheader(t("Expected value"))
    observed, dividends, observed_label, observed_jackpot, next_jackpot = _prize_context()

    left, right = st.columns([1, 1.4])
    with left:
        jackpot = money_input(
            t("Jackpot assumed (A$)"),
            _default_jackpot(observed_jackpot, next_jackpot),
            min_value=1_000_000.0,
            key="ev_jackpot",
            help=t(
                "Defaults to the next advertised jackpot when available; otherwise "
                "the latest observed Division 1 prize."
            ),
        )
        shares = st.number_input(
            t("Winners sharing Division 1"),
            min_value=1,
            max_value=50,
            value=1,
            step=1,
            key="ev_shares",
            help=t("Modelling Division 1 as split between this many winners."),
        )
        use_observed = st.toggle(
            t("Use latest observed dividends for Divisions 2–9"),
            value=bool(observed),
            key="ev_observed",
        )
        bet_type = st.radio(
            t("Bet type"),
            ["standard", "powerhit"],
            format_func=bet_name,
            horizontal=True,
            key="ev_bet",
        )
        if bet_type == "standard":
            units = st.number_input(t("Games"), 1, 500, 1, key="ev_games")
        else:
            units = st.number_input(t("PowerHit entries"), 1, 50, 1, key="ev_entries")

        with st.expander(t("Override any division prize")):
            overrides = {}
            base = observed if (observed and use_observed) else {}
            for division in range(2, 10):
                default = float(base.get(division, 0) or 0)
                value = st.number_input(
                    t("Division {d} prize", d=division),
                    min_value=0.0,
                    value=default,
                    step=float(max(1.0, round(default / 10) or 1.0)),
                    key=f"ev_override_{division}",
                )
                if value:
                    overrides[division] = value

    engine = ExpectedValueEngine()
    prizes_for_model = observed if use_observed else {}
    dividends_for_model = dividends if use_observed else {}
    if bet_type == "standard":
        result = engine.standard_ev(
            int(units),
            jackpot=jackpot,
            div1_shares=int(shares),
            observed=prizes_for_model,
            overrides=overrides,
            dividends=dividends_for_model,
        )
    else:
        result = engine.powerhit_ev(
            int(units),
            jackpot=jackpot,
            div1_shares=int(shares),
            observed=prizes_for_model,
            overrides=overrides,
            dividends=dividends_for_model,
        )

    with right:
        cards(
            [
                {"label": t("Total cost"), "value": money(result.cost, 2)},
                {"label": t("Expected return"), "value": money(result.expected_return, 2)},
                {
                    "label": t("Expected value"),
                    "value": money(result.expected_value, 2),
                    "tone": "pos" if result.expected_value > 0 else "neg",
                },
                {
                    "label": t("Expected ROI"),
                    "value": percent(result.roi, 1),
                    "tone": "pos" if result.roi > 0 else "neg",
                },
            ]
        )
        caption = t("Prize model: {model}", model=result.prize_model)
        if use_observed and observed_label:
            caption += " · " + t("dividends from {label}", label=observed_label)
        st.caption(caption)
        if result.assumptions.get("dividend_dilution"):
            small(
                t(
                    "Lower-division prizes include own-winner dilution: the observed pool "
                    "is shared with this ticket set's expected winning games. Division 1 "
                    "uses the jackpot assumption above."
                )
            )

        df = pd.DataFrame(result.per_division)
        fig = go.Figure(
            go.Bar(
                x=[f"Div {d}" for d in df["division"]],
                y=df["expected_return"],
                text=[money(v, 2) for v in df["expected_return"]],
                textposition="outside",
                marker_color="#22D3A6",
            )
        )
        fig.update_layout(
            title=t("Expected return contributed by each division"),
            yaxis_title=t("A$"),
        )
        st.plotly_chart(style(fig, 330), use_container_width=True)

    display = pd.DataFrame(result.per_division).drop(columns=["diluted"], errors="ignore")
    display["probability"] = display["probability"].map(lambda v: f"{v:.3e}")
    display["one_in"] = display["one_in"].map(
        lambda v: f"{v:,.0f}" if np.isfinite(v) else "—"
    )
    display["prize_estimate"] = display["prize_estimate"].map(lambda v: money(v, 2))
    display["expected_return"] = display["expected_return"].map(lambda v: money(v, 2))
    display["expected_games_hit"] = display["expected_games_hit"].map(lambda v: f"{v:.4f}")
    st.dataframe(
        display.rename(
            columns={
                "division": t("Division"),
                "label": t("Pattern"),
                "probability": t("Probability"),
                "one_in": t("Odds (1 in)"),
                "prize_estimate": t("Prize (estimate)"),
                "expected_games_hit": t("Expected hits"),
                "expected_return": t("Expected return"),
            }
        ),
        hide_index=True,
        use_container_width=True,
    )

    warn(t(PRIZE_MODEL_NOTE))

    st.markdown(f"### {t('Jackpot sensitivity')}")
    low, high = st.slider(
        t("Jackpot range (A$ millions)"), 5, 500, (20, 200), key="sens_range"
    )
    points = list(np.linspace(low, high, 40) * 1_000_000)
    rows = engine.jackpot_sensitivity(
        int(units) if bet_type == "standard" else int(units) * GAME.powerhit_games,
        points,
        div1_shares=int(shares),
        observed=prizes_for_model,
        bet_type=bet_type,
        entries=int(units) if bet_type == "powerhit" else None,
        overrides=overrides,
        dividends=dividends_for_model,
    )
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=[r["jackpot"] / 1e6 for r in rows],
            y=[r["roi"] * 100 for r in rows],
            name=t("Expected ROI"),
            line=dict(color="#7C5CFF", width=3),
        )
    )
    fig.add_hline(y=0, line_dash="dot", line_color="#8B93A7")
    fig.update_layout(
        title=t("Expected ROI vs jackpot (before prize-sharing effects beyond the slider)"),
        xaxis_title=t("Jackpot (A$ millions)"),
        yaxis_title=t("Expected ROI (%)"),
    )
    st.plotly_chart(style(fig, 380), use_container_width=True)

    breakeven = engine.break_even_jackpot(
        int(units) if bet_type == "standard" else int(units) * GAME.powerhit_games,
        div1_shares=int(shares),
        observed=prizes_for_model,
        overrides=overrides,
        dividends=dividends_for_model,
        bet_type=bet_type,
        entries=int(units) if bet_type == "powerhit" else None,
    )
    if breakeven:
        st.markdown(
            t(
                "Modelled break-even jackpot: **{amount}** — and even then, EV is only "
                "zero on average. It says nothing about what will happen to any actual "
                "ticket.",
                amount=money(breakeven),
            )
        )


def _monte_carlo_tab() -> None:
    st.subheader(t("Monte Carlo simulation"))
    small(
        t(
            "Simulates many independent draws for a fixed ticket set. Useful for the "
            "shape of outcomes — how often you lose, how lumpy returns are — not for "
            "estimating odds, which are exact and shown above."
        )
    )
    observed, dividends, _, observed_jackpot, next_jackpot = _prize_context()
    left, right = st.columns([1, 1.5])
    with left:
        games = st.number_input(t("Games per simulation"), 1, 200, 10, key="mc_games")
        simulations = st.select_slider(
            t("Simulations"),
            options=[10_000, 50_000, 100_000, 250_000, 500_000, 1_000_000],
            value=100_000,
            key="mc_sims",
        )
        jackpot = money_input(
            t("Jackpot (A$)"),
            _default_jackpot(observed_jackpot, next_jackpot),
            min_value=1_000_000.0,
            max_value=500_000_000.0,
            key="mc_jackpot",
            help=t(
                "Defaults to the next advertised jackpot when available; otherwise "
                "the latest observed Division 1 prize."
            ),
        )
        seed = st.number_input(t("Simulation seed"), 0, 2**31 - 1, 12345, key="mc_seed")
        run = st.button(t("Run simulation"), type="primary", use_container_width=True)

    if run:
        with st.spinner(t("Simulating {n:,} draws…", n=simulations)):
            result = MonteCarloEngine().simulate(
                games=int(games),
                simulations=int(simulations),
                jackpot=float(jackpot),
                prizes=observed,
                dividends=dividends,
                seed=int(seed),
            )
        st.session_state["mc_result"] = result

    result = st.session_state.get("mc_result")
    if result is None:
        with right:
            small(t("Run a simulation to see the outcome distribution."))
        return

    with right:
        cards(
            [
                {
                    "label": t("At least one prize"),
                    "value": percent(result.any_win_frequency, 3),
                    "sub": t(
                        "independent-games model: {value}",
                        value=percent(result.exact_any_win_probability, 3),
                    ),
                },
                {
                    "label": t("Mean return"),
                    "value": money(result.mean_return, 2),
                    "sub": t("cost {amount}", amount=money(result.cost, 2)),
                },
                {"label": t("Median return"), "value": money(result.median_return, 2)},
                {
                    "label": t("Chance of losing money"),
                    "value": percent(result.loss_probability, 2),
                    "tone": "neg",
                },
            ]
        )
        cards(
            [
                {"label": t("Worst simulated"), "value": money(result.min_return, 2)},
                {
                    "label": t("Best simulated"),
                    "value": money(result.max_return, 2),
                    "tone": "pos",
                },
                {"label": t("Return std. dev."), "value": money(result.return_std, 2)},
                {
                    "label": t("Jackpot hits"),
                    "value": f"{result.jackpot_wins:,}",
                    "sub": t("over {games:,} games", games=result.simulations * result.games),
                },
            ]
        )
        if result.dilution_applied:
            small(
                t(
                    "Lower-division prizes include own-winner dilution: the observed pool "
                    "is shared with this ticket set's expected winning games. Division 1 "
                    "uses the jackpot assumption above."
                )
            )

    histogram = go.Figure(go.Histogram(x=result.sample, nbinsx=60, marker_color="#7C5CFF"))
    histogram.update_layout(
        title=t(
            "Return distribution ({sims:,} simulations, {games} games)",
            sims=result.simulations,
            games=result.games,
        ),
        xaxis_title=t("Total return (A$)"),
        yaxis_title=t("Simulations"),
    )
    st.plotly_chart(style(histogram, 340), use_container_width=True)

    check = pd.DataFrame(
        [
            {
                t("Division"): division,
                t("Simulated frequency"): f"{result.division_frequencies.get(division, 0):.3e}",
                t("Exact probability"): f"{PROB.division_for(division).probability:.3e}",
                t("Ratio (sim / exact)"): (
                    f"{result.division_frequencies.get(division, 0) / PROB.division_for(division).probability:.3f}"
                ),
            }
            for division in range(1, 10)
        ]
    )
    st.markdown(t("**Cross-check against exact probabilities**"))
    st.dataframe(check, hide_index=True, use_container_width=True)
    small(
        t(
            "Ratios near 1.000 confirm the simulator reproduces the closed-form "
            "distribution. A deviation here is simulation noise, never evidence about "
            "the real game. Percentiles: {percentiles}",
            percentiles=" · ".join(
                f"{k}={money(v, 0)}" for k, v in result.percentiles.items()
            ),
        )
    )


def render() -> None:
    bootstrap_page()
    page_header(
        t("Probability & Expected Value"),
        t(
            "Exact combinatorics for the 7/35 + 1/20 game, the true cost of volume, and "
            "a transparent — clearly labelled — expected-value model."
        ),
        eyebrow=t("Step 2 · understand the maths"),
    )
    if data_updater.latest_draw() is None:
        warn(
            t(
                "No draw data yet: prize estimates fall back to typical published "
                "amounts. Refresh data on the Historical Draws page for observed "
                "dividends."
            )
        )

    tabs = st.tabs(
        [
            t("Prize structure"),
            t("Multiple games & bet types"),
            t("Expected value"),
            t("Monte Carlo"),
        ]
    )
    with tabs[0]:
        _structure_tab()
    with tabs[1]:
        _multi_ticket_tab()
    with tabs[2]:
        _ev_tab()
    with tabs[3]:
        _monte_carlo_tab()

    footer()
