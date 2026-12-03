"""Reusable presentation helpers (locale-aware).

Numbers are rendered as HTML balls so a generated ticket reads like a ticket, and
provenance panels are shared so every page shows the same source/timestamp
information. All visible text goes through ``ui.i18n.t``.
"""

from __future__ import annotations

import html
import math
import re

import streamlit as st

from config import STRATEGIES
from ui.i18n import bet_name, disclaimer_short, strategy_name, strategy_tier, t
from ui.theme import inject


def money(value: float | None, decimals: int = 0) -> str:
    if value is None:
        return "—"
    if decimals:
        return f"${value:,.{decimals}f}"
    return f"${value:,.0f}"


def parse_money(text: str | None) -> float | None:
    """Parse a displayed money string, ignoring "$", commas and spaces.

    Returns ``None`` when the text is empty or not a finite number.
    """
    cleaned = re.sub(r"[\s,$]", "", text or "").replace("，", "")
    if not cleaned:
        return None
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _group_money(value: float) -> str:
    """Format an amount with thousands separators, keeping cents only if used."""
    if float(value).is_integer():
        return f"{value:,.0f}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def money_input(
    label: str,
    value: float | None,
    *,
    min_value: float = 0.0,
    max_value: float | None = None,
    key: str | None = None,
    help: str | None = None,
    allow_empty: bool = False,
    regroup: bool = True,
) -> float | None:
    """Money field that shows and accepts thousands separators.

    ``st.number_input`` renders ``20000000`` without grouping, so large jackpot
    amounts are hard to read. This text field keeps a validated float in a
    companion session-state entry, meaning half-typed input never reaches the
    calculators. Invalid input falls back to the last valid amount and is
    flagged instead of silently changing the model.

    Typed values are re-grouped when the field loses focus, so ``15000000``
    becomes ``15,000,000`` rather than staying unreadable. Set ``regroup=False``
    inside ``st.form`` blocks, where Streamlit forbids widget callbacks.
    """
    text_key = key or f"money_{label}"
    valid_key = f"{text_key}__valid"

    if text_key not in st.session_state:
        st.session_state[text_key] = (
            "" if value is None else f"{float(value):,.0f}"
        )
    if valid_key not in st.session_state:
        st.session_state[valid_key] = value

    def _regroup() -> None:
        parsed = parse_money(st.session_state.get(text_key))
        if parsed is not None:
            st.session_state[text_key] = _group_money(parsed)

    raw = st.text_input(
        label, key=text_key, help=help, on_change=_regroup if regroup else None
    )

    if not (raw or "").strip():
        if allow_empty:
            st.session_state[valid_key] = None
            return None
        st.error(t("Enter a dollar amount, for example 20,000,000."))
        return st.session_state[valid_key]

    parsed = parse_money(raw)
    if parsed is None:
        st.error(t("Enter a dollar amount, for example 20,000,000."))
        return st.session_state[valid_key]
    if parsed < min_value:
        st.warning(t("Amount must be at least {amount}.", amount=money(min_value)))
        return st.session_state[valid_key]
    if max_value is not None and parsed > max_value:
        st.warning(t("Amount must be at most {amount}.", amount=money(max_value)))
        return st.session_state[valid_key]

    st.session_state[valid_key] = parsed
    return parsed


def percent(value: float | None, decimals: int = 2) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.{decimals}f}%"


def bootstrap_page() -> None:
    inject()


def page_header(title: str, subtitle: str, eyebrow: str | None = None) -> None:
    """Title/subtitle are passed already translated by the page."""
    eyebrow_html = f'<div class="pb-eyebrow">{html.escape(eyebrow)}</div>' if eyebrow else ""
    st.markdown(
        f"""<div class="pb-header">{eyebrow_html}<h1>{html.escape(title)}</h1>
        <p>{html.escape(subtitle)}</p></div>""",
        unsafe_allow_html=True,
    )


def ball(number: int, variant: str = "main", hit: bool = False, small: bool = False) -> str:
    classes = ["ball", variant]
    if hit:
        classes.append("hit")
    if small:
        classes.append("small")
    return f'<span class="{" ".join(classes)}">{int(number)}</span>'


def balls(mains, powerball=None, winning_mains=None, winning_pb=None, small: bool = False) -> str:
    """Render a ticket. When winning numbers are supplied, matches are outlined."""
    winning_set = set(winning_mains or [])
    parts = []
    for n in mains:
        hit = bool(winning_set) and int(n) in winning_set
        parts.append(ball(n, "main", hit=hit, small=small))
    if powerball is not None:
        parts.append('<span class="pb-sep"></span>')
        pb_hit = winning_pb is not None and int(powerball) == int(winning_pb)
        parts.append(ball(powerball, "pb", hit=pb_hit, small=small))
    return f'<div class="pb-balls">{"".join(parts)}</div>'


def card(label: str, value: str, sub: str | None = None, tone: str = "") -> str:
    tone_class = f" pb-{tone}" if tone else ""
    sub_html = f'<div class="pb-card-sub">{sub}</div>' if sub else ""
    return (
        f'<div class="pb-card"><div class="pb-card-label">{label}</div>'
        f'<div class="pb-card-value{tone_class}">{value}</div>{sub_html}</div>'
    )


def cards(items: list[dict]) -> None:
    columns = st.columns(len(items))
    for column, item in zip(columns, items):
        with column:
            st.markdown(
                card(
                    item.get("label", ""),
                    item.get("value", "—"),
                    item.get("sub"),
                    item.get("tone", ""),
                ),
                unsafe_allow_html=True,
            )
    st.write("")


def badge(tier: str) -> str:
    key = "baseline" if tier.lower() in ("baseline", "基准") else "experimental"
    return f'<span class="badge {key}">{html.escape(tier)}</span>'


def status_badge(status: str) -> str:
    key = "ok" if status in ("ok", "stored", "settled", "unchanged") else "err"
    return f'<span class="badge {key}">{html.escape(t(status))}</span>'


def note(text: str) -> None:
    st.markdown(f'<div class="pb-note">{text}</div>', unsafe_allow_html=True)


def warn(text: str) -> None:
    st.markdown(f'<div class="pb-warn">{text}</div>', unsafe_allow_html=True)


def small(text: str) -> None:
    st.markdown(f'<div class="pb-small">{text}</div>', unsafe_allow_html=True)


def disclaimer() -> None:
    st.markdown(
        f'<div class="pb-note">{html.escape(disclaimer_short())}</div>',
        unsafe_allow_html=True,
    )


def strategy_select(
    label: str | None = None, strategies=None, key: str = "strategy"
):
    from config import STRATEGY_ORDER

    options = strategies or STRATEGY_ORDER
    return st.selectbox(
        label or t("Strategy"),
        options,
        format_func=lambda s: f"{strategy_name(s)} — {strategy_tier(s)}",
        key=key,
    )


def bet_type_label(bet_type: str) -> str:
    return bet_name(bet_type)


def provenance(source: str | None, url: str | None, fetched_at: str | None) -> None:
    bits = [t("Source: {source}", source=source or t("unknown"))]
    if url:
        bits.append(f"URL: {url}")
    if fetched_at:
        bits.append(t("Retrieved: {ts}", ts=fetched_at))
    small(" · ".join(bits))


def strategy_badge_for(slug: str) -> str:
    return badge(strategy_tier(slug))


def footer() -> None:
    st.markdown(
        f'<div class="pb-footer">'
        + t(
            "Australian Powerball Analytics Workbench · local SQLite workbench · every "
            "draw is an independent random event · not affiliated with The Lott or any "
            "lottery operator."
        )
        + "</div>",
        unsafe_allow_html=True,
    )
