"""Dashboard: current jackpot, next draw, latest result and lifetime totals."""

from __future__ import annotations

import streamlit as st

from config import GAME
from services import data_updater, experiment_tracker
from ui.components import (
    balls,
    bet_type_label,
    bootstrap_page,
    cards,
    disclaimer,
    footer,
    money,
    note,
    page_header,
    percent,
    small,
    warn,
)
from ui.i18n import human_date, strategy_name, t


def render() -> None:
    bootstrap_page()
    page_header(
        t("Powerball Analytics Workbench"),
        t(
            "A running statistical experiment: reproducible ticket generation, exact "
            "odds, honest backtesting and a permanent record of every prediction."
        ),
        eyebrow=t("Australian Powerball · 7/35 + Powerball 1/20"),
    )
    disclaimer()

    latest = data_updater.latest_draw()
    balance = experiment_tracker.lifetime_totals()

    if latest is None:
        warn(
            t(
                "No draw history yet. Open Historical Draws (or press Refresh official "
                "draws in the sidebar) to load official results before generating "
                "experiments."
            )
        )

    next_date = data_updater.official.next_draw_date(latest["draw_date"] if latest else None)
    next_number = data_updater.official.next_draw_number(latest["draw_number"] if latest else None)

    jackpot_info = st.session_state.get("jackpot_info")
    if jackpot_info is None:
        jackpot_info = data_updater.dashboard_context().get("jackpot")
        st.session_state["jackpot_info"] = jackpot_info

    jackpot_value = money(jackpot_info["jackpot"]) if jackpot_info else t("Unavailable")
    jackpot_sub = (
        t("advertised estimate · {host}", host=jackpot_info["source_url"].split("//")[-1].split("/")[0])
        if jackpot_info
        else t("live source not reachable — enter an amount on the Probability page")
    )

    cards(
        [
            {
                "label": t("Next jackpot (advertised)"),
                "value": jackpot_value,
                "sub": jackpot_sub,
                "tone": "amber" if jackpot_info else "",
            },
            {
                "label": t("Next draw"),
                "value": t("Draw {n}", n=next_number),
                "sub": human_date(next_date),
                "tone": "blue",
            },
            {
                "label": t("Latest result"),
                "value": t("Draw {n}", n=latest["draw_number"]) if latest else "—",
                "sub": human_date(latest["draw_date"], weekday=False) if latest else t("no data"),
            },
            {
                "label": t("Experiments recorded"),
                "value": f"{balance['experiments']:,}",
                "sub": t("{games:,} games generated", games=balance["games"]),
            },
        ]
    )

    left, right = st.columns([1.25, 1])

    with left:
        st.subheader(t("Latest official result"))
        if latest:
            st.markdown(
                balls(latest["mains"], latest["powerball"]),
                unsafe_allow_html=True,
            )
            div1 = latest.get("div1_prize")
            winners = latest.get("div1_winners")
            advertised = latest.get("jackpot_advertised")
            # Division 1 shown with 0 winners is the jackpot that was offered, not
            # money paid out -- never present it as a payout.
            if winners:
                div1_text = t(
                    "Division 1: {amount} shared by {winners:,} winner(s)",
                    amount=money(div1),
                    winners=winners,
                )
            else:
                div1_text = t("Division 1: no winner")
                if advertised or div1:
                    div1_text += t(
                        " — {amount} jackpot offered", amount=money(advertised or div1)
                    )
            st.markdown(
                f'<div class="pb-card-sub">{div1_text}</div>',
                unsafe_allow_html=True,
            )
            if latest.get("jackpot_rolled_to"):
                small(
                    t(
                        "Jackpot rolled over to Draw {n}. Advertised amounts are "
                        "estimates; the amount actually won is recorded separately.",
                        n=latest["jackpot_rolled_to"],
                    )
                )
            small(
                t(
                    "Source: {source} · retrieved {fetched} · checked {checked}",
                    source=latest["source"],
                    fetched=latest["fetched_at"],
                    checked=latest.get("last_checked_at") or "—",
                )
            )
        else:
            small(t("Nothing stored yet."))

        st.subheader(t("Data freshness"))
        status = data_updater.update_status()
        if status.empty:
            small(t("No collection attempts logged yet."))
        else:
            latest_status = status.iloc[0]
            st.markdown(
                f'<div class="pb-card-sub">'
                + t(
                    "Last attempt: {ts} · {kind} · {status} · {message}",
                    ts=latest_status["ts"],
                    kind=latest_status["kind"],
                    status=f'<b>{t(latest_status["status"])}</b>',
                    message=latest_status["message"] or "",
                )
                + "</div>",
                unsafe_allow_html=True,
            )

    with right:
        st.subheader(t("Lifetime record"))
        roi_tone = "pos" if balance["roi"] > 0 else "neg"
        cards(
            [
                {"label": t("Total staked"), "value": money(balance["cost"])},
                {"label": t("Total returned"), "value": money(balance["returns"])},
            ]
        )
        cards(
            [
                {
                    "label": t("Net"),
                    "value": money(balance["net"]),
                    "tone": "pos" if balance["net"] >= 0 else "neg",
                },
                {
                    "label": t("ROI"),
                    "value": percent(balance["roi"]),
                    "tone": roi_tone,
                },
            ]
        )
        expected = experiment_tracker.naive_benchmark_roi()
        note(
            t(
                "Expected ROI under exact odds with the latest observed dividends is "
                "{roi}. Real results only converge on this after an impractically "
                "large number of draws.",
                roi=percent(expected),
            )
        )

    st.subheader(t("Recently generated tickets"))
    recent = experiment_tracker.experiments_frame(limit=5)
    if recent.empty:
        small(t("No experiments yet — generate a set on the Number Generator page."))
    else:
        for row in recent.to_dict("records"):
            detail = experiment_tracker.experiment_detail(row["experiment_id"])
            generation = detail.get("numbers") if detail else None
            if not generation:
                continue
            preview = generation[:3]
            st.markdown(
                t(
                    "**{id}** · {strategy} · {bet} · {entries} entries · {games} games · "
                    "{cost} · target draw {draw}",
                    id=row["experiment_id"],
                    strategy=strategy_name(row["strategy"]),
                    bet=bet_type_label(row["bet_type"]),
                    entries=row["ticket_count"],
                    games=row["games_count"],
                    cost=money(row["cost"]),
                    draw=row["target_draw_number"],
                )
            )
            st.markdown(
                "".join(balls(game["mains"], game["powerball"], small=True) for game in preview),
                unsafe_allow_html=True,
            )
            if len(generation) > 3:
                small(t("+ {n} more games in the experiment record", n=len(generation) - 3))

    st.markdown(
        f'<div class="pb-card-sub">'
        + t(
            "Rule set in use: {pick} numbers from 1–{pool} plus 1 Powerball from "
            "1–{pb_pool} · {price} per standard game · PowerHit = {ph_games} games "
            "({ph_price}).",
            pick=GAME.main_pick,
            pool=GAME.main_pool,
            pb_pool=GAME.powerball_pool,
            price=money(GAME.price_per_game, 3),
            ph_games=GAME.powerhit_games,
            ph_price=money(GAME.powerhit_price, 2),
        )
        + "</div>",
        unsafe_allow_html=True,
    )
    footer()
