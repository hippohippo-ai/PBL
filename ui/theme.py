"""Dark dashboard theme: CSS injection plus Plotly styling helpers."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

ACCENT = "#7C5CFF"
ACCENT_SOFT = "#9C86FF"
GREEN = "#22D3A6"
RED = "#FF6B81"
AMBER = "#FFC24B"
BLUE = "#44B8FF"
MUTED = "#8B93A7"
SURFACE = "#151A24"
SURFACE_2 = "#1C2230"

CSS = """
<style>
:root {
  --bg: #0B0F17;
  --surface: #151A24;
  --surface-2: #1C2230;
  --border: #262E3F;
  --text: #E7EAF3;
  --muted: #8B93A7;
  --accent: #7C5CFF;
  --accent-soft: #9C86FF;
  --green: #22D3A6;
  --red: #FF6B81;
  --amber: #FFC24B;
  --blue: #44B8FF;
}

.stApp {
  background:
    radial-gradient(1200px 600px at 12% -10%, rgba(124,92,255,0.16), transparent 60%),
    radial-gradient(900px 500px at 88% 0%, rgba(68,184,255,0.10), transparent 55%),
    var(--bg);
  color: var(--text);
}

section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #10141D 0%, #0C1017 100%);
  border-right: 1px solid var(--border);
}

section[data-testid="stSidebar"] * { color: #D9DEEC; }

h1, h2, h3, h4 { color: var(--text) !important; letter-spacing: -0.01em; }
p, label, span, div { color: inherit; }

.pb-header { margin: 0 0 1.2rem 0; }
.pb-header h1 {
  font-size: 1.9rem; margin: 0; font-weight: 700;
  background: linear-gradient(92deg, #FFFFFF 10%, var(--accent-soft) 90%);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}
.pb-header p { margin: .35rem 0 0 0; color: var(--muted); font-size: .92rem; max-width: 70ch; }
.pb-eyebrow {
  display: inline-block; font-size: .68rem; letter-spacing: .16em;
  text-transform: uppercase; color: var(--accent-soft);
  border: 1px solid rgba(124,92,255,.35); background: rgba(124,92,255,.10);
  padding: .18rem .5rem; border-radius: 999px; margin-bottom: .55rem;
}

.pb-card {
  background: linear-gradient(180deg, var(--surface-2) 0%, var(--surface) 100%);
  border: 1px solid var(--border); border-radius: 14px;
  padding: 1rem 1.1rem; height: 100%;
}
.pb-card-label {
  font-size: .7rem; letter-spacing: .12em; text-transform: uppercase;
  color: var(--muted); margin-bottom: .35rem;
}
.pb-card-value { font-size: 1.55rem; font-weight: 700; line-height: 1.15; }
.pb-card-sub { font-size: .76rem; color: var(--muted); margin-top: .3rem; }
.pb-pos { color: var(--green); }
.pb-neg { color: var(--red); }
.pb-amber { color: var(--amber); }
.pb-blue { color: var(--blue); }

.ball {
  display: inline-flex; align-items: center; justify-content: center;
  width: 2.35rem; height: 2.35rem; border-radius: 50%;
  font-weight: 700; font-size: .92rem; margin-right: .32rem;
  color: #0B0F17; background: #E7EAF3;
  box-shadow: inset 0 -2px 0 rgba(0,0,0,.18);
}
.ball.main { background: linear-gradient(160deg, #FFFFFF 0%, #C9D2E6 100%); }
.ball.pb { background: linear-gradient(160deg, #FFC24B 0%, #F59E0B 100%); }
.ball.small { width: 1.85rem; height: 1.85rem; font-size: .78rem; }
.ball.hit { outline: 2px solid var(--green); outline-offset: 2px; }

.pb-balls { display: flex; flex-wrap: wrap; align-items: center; gap: .1rem; padding: .2rem 0; }
.pb-sep { width: .5rem; }

.badge {
  display: inline-block; font-size: .68rem; font-weight: 600;
  padding: .12rem .45rem; border-radius: 999px; letter-spacing: .04em;
}
.badge.baseline { background: rgba(68,184,255,.14); color: var(--blue); border: 1px solid rgba(68,184,255,.3); }
.badge.experimental { background: rgba(255,194,75,.12); color: var(--amber); border: 1px solid rgba(255,194,75,.3); }
.badge.ok { background: rgba(34,211,166,.12); color: var(--green); border: 1px solid rgba(34,211,166,.3); }
.badge.err { background: rgba(255,107,129,.12); color: var(--red); border: 1px solid rgba(255,107,129,.3); }

.pb-note {
  border-left: 3px solid var(--accent); background: rgba(124,92,255,.07);
  padding: .7rem .9rem; border-radius: 0 10px 10px 0; font-size: .84rem;
  color: #C7CDE0; margin: .6rem 0;
}
.pb-warn {
  border-left: 3px solid var(--amber); background: rgba(255,194,75,.07);
  padding: .7rem .9rem; border-radius: 0 10px 10px 0; font-size: .84rem;
  color: #E4D6B4; margin: .6rem 0;
}
.pb-small { font-size: .76rem; color: var(--muted); }

div[data-testid="stMetricValue"] { font-size: 1.5rem; }
div[data-testid="stMetricLabel"] { color: var(--muted); }

.stTabs [data-baseweb="tab-list"] { gap: .4rem; }
.stTabs [data-baseweb="tab"] {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: 10px; padding: .35rem .9rem;
}
.stTabs [aria-selected="true"] {
  background: rgba(124,92,255,.16) !important;
  border-color: rgba(124,92,255,.5) !important;
}

div[data-testid="stDataFrame"] { border-radius: 12px; overflow: hidden; }

.pb-footer {
  margin-top: 2.2rem; padding-top: .9rem; border-top: 1px solid var(--border);
  color: var(--muted); font-size: .72rem;
}
</style>
"""


def inject() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def style(fig: go.Figure, height: int = 360) -> go.Figure:
    """Apply the dashboard's transparent dark Plotly look."""
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#D9DEEC", size=12),
        margin=dict(l=12, r=12, t=48, b=12),
        height=height,
        legend=dict(bgcolor="rgba(0,0,0,0)", orientation="h", y=-0.18),
        colorway=[ACCENT, BLUE, GREEN, AMBER, RED, ACCENT_SOFT, "#5AD1A0", "#E07A5F"],
    )
    fig.update_xaxes(gridcolor="rgba(139,147,167,0.14)", zeroline=False)
    fig.update_yaxes(gridcolor="rgba(139,147,167,0.14)", zeroline=False)
    return fig
