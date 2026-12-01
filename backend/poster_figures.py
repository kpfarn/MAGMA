"""Poster-quality figures for the strongest research result in the project.

The stock lead-lag PageRank graph is the research workbench; its return
evaluation is weak and mostly negative. The strongest medium-term signal found
so far is the cross-asset graph stress buy rule (protocol GSB-2): a 15-node
graph flags systemic stress, SPY reclaims its 20-day average, and the signal
buys for 12 months.

Eight clean, print-ready figures:

0. ``fig0_method.png``   — how peer momentum is built: universe, downside
   lead-lag graph, score, and top-10 portfolio.
1. ``fig1_method.png``   — the common-factor graph, the stress history, and a
   real 2020 trigger example.
2. ``fig2_result.png``   — value of $10,000 for the method baseline,
   risk-controlled switch and return-max switch vs both SPY benchmarks, plus calendar-year
   returns.
3. ``fig3_robustness.png`` — 48-combination grid and the non-overlapping check.
4. ``fig5_recommendation_pipeline.png`` — the method decision flow: GSB-2
   timing first, then the event (rebound) or gap (peer-momentum) sleeve.
5. ``fig6_method_menu.png`` — method baseline, risk-controlled switch and return-max switch,
   with average and worst-offset drawdown panels.
6. ``fig7_lead_lag_architecture.png`` — a poster-sized network snapshot of the
   downside lead-lag graph plus the four construction steps.
7. ``fig8_equations.png`` — the central equations, plainly labelled:
   absorption ratio, VIX, 126-21 momentum, downside lead-lag edge, and
   peer score.

Usage (from the repo root)::

    venv/bin/python backend/poster_figures.py
    venv/bin/python backend/poster_figures.py --theme magma-dark --only concept
    venv/bin/python backend/poster_figures.py --theme light --only concept
    venv/bin/python backend/poster_figures.py --only method
    venv/bin/python backend/poster_figures.py --only result
    venv/bin/python backend/poster_figures.py --only recommend

Outputs land in ``docs/figures/``.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.lines
import matplotlib.patheffects as pe
import matplotlib.text
import matplotlib.ticker
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle, Wedge

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "data" / "demo"
PRICES = ROOT / "data" / "external" / "market_graph_v1" / "prices.csv"
OUT = ROOT / "docs" / "figures"

# Print width in inches and the smallest printed text size. Figures are
# drawn at POSTER_WIDTH so that text stays legible when scaled to a column.
POSTER_WIDTH = 11.0
MIN_FONT = 10.5
OUTPUT_DPI = 600

# ---------------------------------------------------------------------------
# Theme (the Magma app palette on a white print background is the default;
# the dark Magma variant and the original light/dark themes stay available)
# ---------------------------------------------------------------------------

THEMES = {
    "magma": {
        "bg": "#ffffff",
        "panel": "#ffffff",
        "panel2": "#fdf4f1",
        "edge": "#e7d3cc",
        "grid": "#f4e7e2",
        "text": "#1c1312",
        "muted": "#6b5a57",
        "faint": "#8c7a76",
        "blue": "#d64541",
        "sky": "#e0662a",
        "green": "#d9661f",
        "positive": "#2f855a",
        "amber": "#a16207",
        "orange": "#d9541f",
        "red": "#c53030",
        "rose": "#d97a72",
        "purple": "#b05a2a",
        "slate": "#a8a29e",
    },
    "magma-dark": {
        "bg": "#080808",
        "panel": "#0d0d0f",
        "panel2": "#131315",
        "edge": "#38201f",
        "grid": "#241a1a",
        "text": "#f5f0ef",
        "muted": "#aaa1a0",
        "faint": "#918889",
        "blue": "#f46468",
        "sky": "#ff9a5c",
        "green": "#f2a24a",
        "positive": "#4ade80",
        "amber": "#e2c673",
        "orange": "#ff9a5c",
        "red": "#f05245",
        "rose": "#ffb3b0",
        "purple": "#d97a45",
        "slate": "#8a7f80",
    },
    "light": {
        "bg": "#ffffff",
        "panel": "#ffffff",
        "panel2": "#f6f8fb",
        "edge": "#d5dde7",
        "grid": "#e9eef5",
        "text": "#111827",
        "muted": "#4b5563",
        "faint": "#8a94a6",
        "blue": "#2563eb",
        "sky": "#0ea5e9",
        "green": "#16a34a",
        "positive": "#15803d",
        "amber": "#d97706",
        "orange": "#ea580c",
        "red": "#dc2626",
        "rose": "#f87171",
        "purple": "#7c3aed",
        "slate": "#94a3b8",
    },
    "dark": {
        "bg": "#0b0f14",
        "panel": "#121821",
        "panel2": "#0f151d",
        "edge": "#243040",
        "grid": "#1e2937",
        "text": "#e6edf3",
        "muted": "#8b9bb0",
        "faint": "#64748b",
        "blue": "#3b82f6",
        "sky": "#38bdf8",
        "green": "#22c55e",
        "positive": "#4ade80",
        "amber": "#f59e0b",
        "orange": "#f97316",
        "red": "#ef4444",
        "rose": "#fda4af",
        "purple": "#a855f7",
        "slate": "#94a3b8",
    },
}


def apply_theme(name: str) -> dict:
    c = THEMES[name]
    plt.rcParams.update(
        {
            "figure.facecolor": c["bg"],
            "axes.facecolor": c["panel"],
            "axes.edgecolor": c["edge"],
            "axes.labelcolor": c["text"],
            "text.color": c["text"],
            "xtick.color": c["muted"],
            "ytick.color": c["muted"],
            "grid.color": c["grid"],
            "font.family": ["Roboto", "DejaVu Sans"],
            "font.size": 11,
            "axes.titlesize": 14,
            "axes.titleweight": "bold",
            "axes.labelsize": 11,
            "legend.fontsize": 10,
            "savefig.facecolor": c["bg"],
        }
    )
    return c


def style_axis(ax, c: dict, grid_axis: str = "y") -> None:
    ax.grid(axis=grid_axis, alpha=0.9, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(c["edge"])
    ax.tick_params(length=0)


def panel_title(
    ax, c: dict, title: str, subtitle: str,
    fontsize: float = 14, subtitle_size: float = 10, pad: float = 18,
) -> None:
    ax.set_title(title, loc="left", pad=pad, fontsize=fontsize)
    ax.text(
        0.0, 1.008, subtitle,
        transform=ax.transAxes, fontsize=subtitle_size, color=c["muted"],
        va="bottom", linespacing=1.35,
    )


def _merged_spans(
    mask: pd.Series, max_gap_days: int = 21,
) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Contiguous true runs, merging runs separated by a short gap."""
    dates = list(mask.index[mask.fillna(False)])
    if not dates:
        return []
    spans = []
    start = previous = dates[0]
    for date in dates[1:]:
        if (date - previous).days <= max_gap_days:
            previous = date
        else:
            spans.append((start, previous))
            start = previous = date
    spans.append((start, previous))
    return spans


def load_json(name: str) -> dict:
    with open(DEMO / name) as handle:
        return json.load(handle)


def pct(value: float, digits: int = 1) -> str:
    return f"{value * 100:+.{digits}f}%"


def load_prices() -> pd.DataFrame:
    if not PRICES.exists():
        raise FileNotFoundError(
            f"{PRICES} is missing; run `make graph-buy` to rebuild the cross-asset cache"
        )
    return pd.read_csv(PRICES, index_col=0, parse_dates=True)


def _hold_mask(index: pd.DatetimeIndex, dates, hold: int) -> np.ndarray:
    """In the market from the close after each signal for ``hold`` sessions."""
    position = {d: i for i, d in enumerate(index)}
    mask = np.zeros(len(index), dtype=bool)
    for date in pd.to_datetime(list(dates)):
        i = position[date]
        mask[i + 1 : min(len(index), i + 1 + hold)] = True
    return np.concatenate([[False], mask[:-1]])


def strategy_curves(prices: pd.DataFrame, events: list[dict], horizon: int = 252,
                    cost: float = 0.0010) -> dict:
    """Growth of $1 for SPY, GSB-2, the trend-filtered GSB-2 and 12-month momentum.

    GSB-2 is in SPY for ``horizon`` sessions after each signal (entry at the
    next close) and in T-bills otherwise.  The trend-filtered rule keeps those
    windows, and outside them holds SPY only while it closes above its 200-session
    average.  Momentum holds SPY when its trailing ``horizon``-session return is
    positive.  All use only information through the prior close and pay ``cost``
    per switch.  Cash earns nothing.
    """
    spy = prices["SPY"].dropna()
    daily = spy.pct_change().fillna(0.0).to_numpy()

    gsb = _hold_mask(spy.index, [e["signal_date"] for e in events], horizon)
    above_200 = (spy > spy.rolling(200).mean()).shift(1, fill_value=False).to_numpy()
    trend_gap = above_200 & ~gsb
    trailing = (spy / spy.shift(horizon) - 1.0) > 0
    momentum = trailing.shift(1, fill_value=False).to_numpy()

    def run(exposure: np.ndarray) -> dict:
        e = exposure.astype(float)
        switches = np.abs(np.diff(np.concatenate([[0.0], e])))
        curve = pd.Series(np.cumprod(1.0 + e * daily - cost * switches), index=spy.index)
        years = (curve.index[-1] - curve.index[0]).days / 365.25
        cagr = float(curve.iloc[-1] ** (1 / years) - 1.0)
        drawdown = curve / curve.cummax() - 1.0
        max_dd = float(drawdown.min())
        return {"curve": curve, "drawdown": drawdown, "cagr": cagr, "max_dd": max_dd,
                "calmar": cagr / abs(max_dd), "time": float(e.mean()),
                "final": float(curve.iloc[-1])}

    return {
        "buy_hold": run(np.ones(len(spy), dtype=bool)),
        "gsb2": run(gsb),
        "trend_gap": pd.Series(trend_gap, index=spy.index),
        "combined": run(gsb | trend_gap),
        "trend_only": run(above_200),
        "momentum": run(momentum),
        "signal_index": spy.index,
    }


def gsb_episodes(events: list[dict], prices: pd.DataFrame | None = None,
                 gap_days: int = 120) -> pd.DataFrame:
    """GSB-2 signals grouped into stress episodes (signals > gap_days apart start a new one).

    With ``prices``, also reports the SPY return over the 252 sessions before each signal.
    """
    frame = pd.DataFrame(events)
    frame["date"] = pd.to_datetime(frame["signal_date"])
    frame = frame.sort_values("date").reset_index(drop=True)
    if prices is not None:
        spy = prices["SPY"].dropna()
        pos = spy.index.get_indexer(frame["date"], method="ffill")
        frame["prior252"] = [
            spy.iloc[i] / spy.iloc[i - 252] - 1.0 if i >= 252 else np.nan for i in pos
        ]
    episode = (frame["date"].diff().dt.days.fillna(np.inf) > gap_days).cumsum()
    grouped = frame.groupby(episode)
    out = pd.DataFrame({
        "start": grouped["date"].first(),
        "n": grouped["date"].size(),
        "r252": grouped["r252"].mean(),
        "mdd63": grouped["mdd63"].min(),
    })
    if prices is not None:
        out["prior252"] = grouped["prior252"].mean()
    return out.reset_index(drop=True)


def screener_episodes(records: list[dict], mode: str = "rebound", horizon: int = 21) -> pd.DataFrame:
    """Per-episode mean excess over SPY for one screener basket and horizon."""
    frame = pd.DataFrame(records)
    frame = frame[(frame["mode"] == mode) & (frame["horizon"] == horizon)]
    grouped = frame.groupby("episode")
    return pd.DataFrame({
        "start": pd.to_datetime(grouped["date"].min()),
        "n": grouped["date"].size(),
        "excess": grouped["excess_spy"].mean(),
    }).reset_index(drop=True)


def _save(fig, path: Path) -> None:
    # Enforce a floor, not a ceiling: figures with deliberately larger tick
    # labels and text keep their sizes.
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            for label in axis.get_ticklabels():
                if label.get_fontsize() < MIN_FONT:
                    label.set_fontsize(MIN_FONT)
    for text in fig.findobj(matplotlib.text.Text):
        if text.get_text() and text.get_fontsize() < MIN_FONT:
            text.set_fontsize(MIN_FONT)
    fig.savefig(path, dpi=OUTPUT_DPI, bbox_inches="tight")
    plt.close(fig)


def make_recommendation_pipeline(c: dict, path: Path) -> None:
    """Decision flow: check GSB-2 first, then the trend rule (portrait column)."""
    width, height = 7.4, 10.9
    fig = plt.figure(figsize=(width, height))
    bg = fig.add_axes([0, 0, 1, 1])
    bg.set_xlim(0, width)
    bg.set_ylim(0, height)
    bg.axis("off")

    bg.text(0.55, height - 0.42, "Check GSB-2 First,\nThen the Trend Rule",
            fontsize=26, fontweight="bold", va="top", linespacing=1.12)
    bg.text(0.55, height - 1.72,
            "If GSB-2 is not firing, the trend rule chooses SPY or cash.",
            fontsize=13.5, color=c["muted"], va="top")

    def box(x0, y0, w, h, kicker, title, accent, fill=None,
            kicker_size=12.5, title_size=20, title_y=None):
        bg.add_patch(FancyBboxPatch(
            (x0, y0), w, h, boxstyle="round,pad=0.02,rounding_size=0.10",
            facecolor=fill or c["panel2"], edgecolor=c["edge"],
            linewidth=1.2, zorder=2,
        ))
        bg.add_patch(FancyBboxPatch(
            (x0, y0 + h - 0.08), w, 0.08, boxstyle="round,pad=0,rounding_size=0.04",
            facecolor=accent, edgecolor="none", zorder=3,
        ))
        bg.text(x0 + 0.28, y0 + h - 0.34, kicker, fontsize=kicker_size,
                fontweight="bold", color=accent, va="center", zorder=4)
        bg.text(x0 + 0.28, y0 + h - 0.82 if title_y is None else y0 + title_y,
                title, fontsize=title_size, fontweight="bold", va="top",
                zorder=4, linespacing=1.18)

    def arrow(p0, p1, label, color, label_dx=0.14, lw=2.4, label_size=14):
        bg.add_patch(FancyArrowPatch(p0, p1, arrowstyle="-|>", mutation_scale=18,
                                     color=color, lw=lw, zorder=1))
        mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        bg.text(mx + label_dx, my, label, fontsize=label_size, fontweight="bold",
                color=color, va="center")

    # ---- Check 1 ------------------------------------------------------
    x0, y0, w, h = 0.55, 6.25, 6.30, 2.62
    box(x0, y0, w, h,
        kicker="CHECK 1 · GSB-2 (GRAPH STRESS BUY, V2)",
        title="Is stress on AND has SPY\nreclaimed its 20-day average?",
        accent=c["green"], title_size=20, title_y=1.88)

    # Two text columns keep the box compact and each condition readable.
    for tx, label, body in [
        (x0 + 0.28, "STRESS", "AR in the top 10% of two years\nor VIX ≥ 30"),
        (x0 + 3.35, "TRIGGER", "SPY closes back above\nits 20-day average"),
    ]:
        bg.text(tx, y0 + 0.78, label, fontsize=10.5, fontweight="bold",
                color=c["green"], va="center", zorder=4)
        bg.text(tx, y0 + 0.58, body, fontsize=11.5, color=c["muted"],
                va="top", zorder=4, linespacing=1.35)

    # ---- Branch: buy, or check the trend rule -------------------------
    left_w = 2.85
    right_x = 0.55 + left_w + 0.30
    right_w = 6.85 - right_x
    branch_y, branch_h = 3.95, 1.72

    box(0.55, branch_y, left_w, branch_h,
        kicker="YES · HOLD 252 SESSIONS", title="Buy the turn",
        accent=c["green"], fill=c["panel"], kicker_size=11.5, title_size=22,
        title_y=0.93)
    box(right_x, branch_y, right_w, branch_h,
        kicker="CHECK 2 · TREND RULE", title="SPY above its\n200-day average?",
        accent=c["blue"], kicker_size=11.5, title_size=18, title_y=0.92)

    arrow((0.55 + left_w / 2, y0), (0.55 + left_w / 2, branch_y + branch_h),
          "YES", c["green"], label_dx=0.16)
    arrow((right_x + right_w / 2, y0), (right_x + right_w / 2, branch_y + branch_h),
          "NO", c["muted"], lw=2.2, label_dx=0.16)

    bg.text(0.55 + 0.28, 3.52,
            "No checks until the\n252-session window closes.",
            fontsize=10.8, color=c["muted"], va="top", linespacing=1.35)

    # ---- Trend-rule outcomes ------------------------------------------
    out_y, out_h, out_w = 2.05, 1.22, (right_w - 0.18) / 2
    box(right_x, out_y, out_w, out_h, kicker="YES", title="Hold SPY",
        accent=c["blue"], fill=c["panel"], kicker_size=12, title_size=18,
        title_y=0.72)
    box(right_x + out_w + 0.18, out_y, out_w, out_h, kicker="NO",
        title="Hold cash", accent=c["slate"], fill=c["panel"],
        kicker_size=12, title_size=18, title_y=0.72)
    arrow((right_x + 0.62, branch_y), (right_x + 0.62, out_y + out_h),
          "YES", c["blue"], label_dx=0.14, lw=2.4, label_size=13)
    arrow((right_x + right_w - 0.62, branch_y),
          (right_x + right_w - 0.62, out_y + out_h),
          "NO", c["muted"], label_dx=0.14, lw=2.2, label_size=13)

    # ---- Rule strip ---------------------------------------------------
    bg.add_patch(FancyBboxPatch(
        (0.55, 0.58), 6.30, 0.95,
        boxstyle="round,pad=0.004,rounding_size=0.06",
        facecolor=c["panel2"], edgecolor=c["edge"], linewidth=1.0, zorder=1,
    ))
    bg.text(0.78, 1.33, "THE RULE", fontsize=11, fontweight="bold",
            color=c["green"], va="center")
    bg.text(0.78, 1.06,
            "Stress (AR top 10% or VIX ≥ 30)  +  SPY back above its 20-day avg",
            fontsize=10.8, color=c["text"], va="center")
    bg.text(0.78, 0.78,
            "→  buy next close, hold 252 sessions  ·  else the 200-day rule: SPY or cash",
            fontsize=10.8, color=c["text"], va="center")

    bg.text(0.55, 0.22,
            "Illustrative decision path · historical evidence, forward test open · not investment advice.",
            fontsize=10.5, color=c["faint"], va="bottom")

    _save(fig, path)


def make_method_pipeline(c: dict, path: Path) -> None:
    """Poster-sized decision flow: GSB-2 timing, then the sleeve."""
    width, height = 9.5, 14.5
    fig = plt.figure(figsize=(width, height))
    bg = fig.add_axes([0, 0, 1, 1])
    bg.set_xlim(0, width)
    bg.set_ylim(0, height)
    bg.axis("off")

    bg.text(0.55, height - 0.45,
            "Check GSB-2 First,\nThen Choose the Sleeve",
            fontsize=30, fontweight="bold", va="top", linespacing=1.06)
    bg.text(0.55, height - 1.95,
            "Timing decides when. The sleeve decides what.",
            fontsize=17, color=c["muted"], va="top")

    def box(x0, y0, w, h, kicker, title, accent, fill=None,
            kicker_size=15.0, title_size=22, title_y=None):
        bg.add_patch(FancyBboxPatch(
            (x0, y0), w, h, boxstyle="round,pad=0.02,rounding_size=0.10",
            facecolor=fill or c["panel2"], edgecolor=c["edge"],
            linewidth=1.4, zorder=2,
        ))
        bg.add_patch(FancyBboxPatch(
            (x0, y0 + h - 0.10), w, 0.10, boxstyle="round,pad=0,rounding_size=0.04",
            facecolor=accent, edgecolor="none", zorder=3,
        ))
        bg.text(x0 + 0.32, y0 + h - 0.42, kicker, fontsize=kicker_size,
                fontweight="bold", color=accent, va="center", zorder=4)
        bg.text(x0 + 0.32, y0 + (h - 0.82 if title_y is None else title_y),
                title, fontsize=title_size, fontweight="bold", va="top",
                zorder=4, linespacing=1.16)

    def arrow(p0, p1, label=None, color=None, label_dx=0.14, lw=2.6,
              label_size=16):
        bg.add_patch(FancyArrowPatch(p0, p1, arrowstyle="-|>", mutation_scale=20,
                                     color=color, lw=lw, zorder=1))
        if label:
            mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
            bg.text(mx + label_dx, my, label, fontsize=label_size,
                    fontweight="bold", color=color, va="center")

    # ---- Timing check --------------------------------------------------
    box(0.55, 9.15, 8.40, 3.05,
        kicker="CHECK 1 · GSB-2 TIMING",
        title="Is stress on AND has SPY\nreclaimed its 20-day average?",
        accent=c["red"], title_size=23, title_y=1.85)
    bg.text(0.85, 9.90,
            "STRESS  absorption top 10% of two years, or VIX ≥ 30",
            fontsize=15.5, fontweight="bold", color=c["red"], va="center", zorder=4)
    bg.text(0.85, 9.55,
            "TRIGGER  SPY closes back above its 20-day average",
            fontsize=15.5, fontweight="bold", color=c["red"], va="center", zorder=4)
    bg.text(0.85, 9.32,
            "No signal → gap date.",
            fontsize=14.5, color=c["muted"], va="center", zorder=4)

    # ---- YES: event sleeve --------------------------------------------
    box(0.55, 5.70, 3.85, 2.90,
        kicker="YES · EVENT SLEEVE", title="Rebound top-10",
        accent=c["blue"], fill=c["panel"], kicker_size=15.0,
        title_size=24, title_y=1.75)
    bg.text(0.87, 6.95,
            "84-session reversal + drawdown\nabove the 20-day average",
            fontsize=14.5, color=c["muted"], va="top", linespacing=1.30, zorder=4)
    bg.text(0.87, 6.05,
            "hold 21 sessions", fontsize=15.5, fontweight="bold",
            color=c["blue"], va="center", zorder=4)

    # ---- NO: gap sleeve ------------------------------------------------
    box(4.95, 7.55, 4.00, 1.15,
        kicker="NO · GAP DATE", title="Trailing 2-period winner?",
        accent=c["red"], fill=c["panel"], kicker_size=15.0,
        title_size=17.5, title_y=0.45)

    sub_y, sub_h, sub_w, sub_gap = 5.70, 1.65, 1.90, 0.20
    mom_x = 4.95
    peer_x = mom_x + sub_w + sub_gap
    box(mom_x, sub_y, sub_w, sub_h,
        kicker="MOMENTUM", title="Momentum", accent=c["blue"],
        fill=c["panel"], kicker_size=12.5, title_size=17.5, title_y=1.00)
    bg.text(mom_x + 0.20, sub_y + 0.55, "126-21 / 63d vol\n252d · max 2/sector",
            fontsize=12.5, color=c["muted"], va="top", linespacing=1.20, zorder=4)
    box(peer_x, sub_y, sub_w, sub_h,
        kicker="PEER", title="Peer", accent=c["rose"],
        fill=c["panel"], kicker_size=12.5, title_size=17.5, title_y=1.00)
    bg.text(peer_x + 0.20, sub_y + 0.55, "downside\nlead-lag top-10",
            fontsize=12.5, color=c["muted"], va="top", linespacing=1.20, zorder=4)

    arrow((2.47, 9.15), (2.47, 8.60), "YES", c["blue"],
          label_dx=0.14, label_size=16)
    arrow((6.95, 9.15), (6.95, 8.70), "NO", c["red"],
          label_dx=0.14, label_size=16)
    arrow((5.90, 7.55), (5.90, 7.35), None, c["red"], lw=2.1)
    arrow((8.00, 7.55), (8.00, 7.35), None, c["rose"], lw=2.1)

    # ---- Rule strip ----------------------------------------------------
    bg.add_patch(FancyBboxPatch(
        (0.55, 1.75), 8.40, 3.30,
        boxstyle="round,pad=0.004,rounding_size=0.07",
        facecolor=c["panel2"], edgecolor=c["edge"], linewidth=1.2, zorder=1,
    ))
    bg.text(0.85, 4.62, "RULE",
            fontsize=16, fontweight="bold", color=c["red"], va="center")
    bg.text(0.85, 4.10,
            "Gap dates: hold the stronger of peer or momentum.",
            fontsize=20, fontweight="bold", color=c["text"], va="center")
    bg.text(0.85, 3.58,
            "GSB holds: rebound top-10. Research prospect; not forward-tested.",
            fontsize=15.5, color=c["text"], va="center")
    bg.text(0.85, 3.08,
            "20 bps round trip · 21-session hold · point-in-time top-200 universe",
            fontsize=13.5, color=c["muted"], va="center")

    bg.text(0.55, 0.55,
            "Historical evidence only · not investment advice.",
            fontsize=13.5, color=c["faint"], va="bottom")

    _save(fig, path)


def make_peer_method(c: dict, path: Path) -> None:
    """Figure 0: how the downside peer-momentum sleeve is built."""
    example = load_json("peer_method_example.json")
    edges = example["edges"]
    node_scores = example.get("node_scores", {})
    picks = example["picks"]
    pair = example["pair"]

    fig = plt.figure(figsize=(11.0, 9.6))
    grid = fig.add_gridspec(
        2, 2, left=0.045, right=0.975, top=0.855, bottom=0.075,
        wspace=0.10, hspace=0.16,
    )
    axes = [[fig.add_subplot(grid[i, j]) for j in range(2)] for i in range(2)]
    for row in axes:
        for ax in row:
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            ax.set_xticks([])
            ax.set_yticks([])
            ax.set_facecolor(c["panel2"])
            for spine in ax.spines.values():
                spine.set_color(c["edge"])
                spine.set_linewidth(1.0)

    fig.text(0.045, 0.965, "How Peer Momentum Is Built",
             fontsize=26, fontweight="bold", va="top")
    fig.text(
        0.045, 0.915,
        "A downside-conditioned lead-lag graph, a leader-return score, and a weekly top-10 basket.",
        fontsize=12.5, color=c["muted"], va="top",
    )

    def heading(ax, kicker, title, title_size=15.5):
        ax.text(0.05, 0.93, kicker, fontsize=10.0, fontweight="bold",
                color=c["red"], va="top")
        ax.text(0.05, 0.84, title, fontsize=title_size, fontweight="bold",
                va="top", linespacing=1.12)

    # ---- 1. Universe and down-day signal ------------------------------
    ax = axes[0][0]
    heading(ax, "1 · UNIVERSE & DOWN-DAY SIGNAL", "200 liquid names,\n126 sessions of returns", title_size=13.8)
    ax.text(0.05, 0.52,
            "Only leader down days\nform the edge.",
            fontsize=9.6, color=c["muted"], va="top", linespacing=1.30)
    points = pair.get("points", [])
    sax = ax.inset_axes([0.46, 0.10, 0.50, 0.50])
    if points:
        xs = np.array([p["x"] * 100 for p in points])
        ys = np.array([p["y"] * 100 for p in points])
        sax.scatter(xs, ys, s=12, color=c["blue"], alpha=0.7,
                    edgecolors="none", zorder=3)
        if len(xs) > 2:
            slope, intercept = np.polyfit(xs, ys, 1)
            grid = np.linspace(xs.min(), xs.max(), 20)
            sax.plot(grid, slope * grid + intercept, color=c["text"], lw=1.2, zorder=4)
        sax.axhline(0, color=c["muted"], lw=0.7, zorder=1)
        sax.axvline(0, color=c["muted"], lw=0.7, zorder=1)
    sax.set_xlabel("leader down-day return (%)", fontsize=7.0)
    sax.set_ylabel("follower next day (%)", fontsize=7.0)
    sax.tick_params(labelsize=6.2, length=2)
    sax.set_title(
        f"{pair['leader']} down → {pair['follower']} next day · r = {pair.get('corr', 0):.2f}",
        loc="left", fontsize=7.2, color=c["muted"], pad=2,
    )
    sax.set_facecolor(c["panel2"])
    for spine in sax.spines.values():
        spine.set_color(c["edge"])
        spine.set_linewidth(0.8)

    # ---- 2. Downside lead-lag graph -----------------------------------
    ax = axes[0][1]
    heading(ax, "2 · DOWNSIDE LEAD-LAG GRAPH", "Who follows whom after a down day", title_size=13.0)
    weight_map = {(edge["leader"], edge["follower"]): edge["weight"] for edge in edges}
    graph_pairs = [
        (pair["leader"], pair["follower"]),
        ("IBM", "ISRG"),
        ("NOW", "ILMN"),
    ]
    rows = [0.62, 0.37, 0.12]
    for (leader, follower), y in zip(graph_pairs, rows):
        if leader not in node_scores or follower not in node_scores:
            continue
        weight = weight_map.get((leader, follower), 0.5)
        highlighted = leader == pair["leader"] and follower == pair["follower"]
        color = c["red"] if highlighted else c["slate"]
        ax.annotate(
            "", xy=(0.80, y), xytext=(0.20, y),
            arrowprops=dict(arrowstyle="-|>", color=color,
                            lw=0.9 + 2.4 * weight, shrinkA=18, shrinkB=18,
                            mutation_scale=12),
        )
        ax.text(0.50, y + 0.045, f"{weight:.2f}", fontsize=6.8,
                color=color, ha="center", va="bottom")
        for name, x, role in ((leader, 0.13, "leader"), (follower, 0.87, "follower")):
            node_color = c["red"] if role == "leader" else c["slate"]
            ax.add_patch(Circle((x, y), 0.065, facecolor=node_color,
                                edgecolor=c["bg"], linewidth=1.8, zorder=5))
            ax.text(x, y, name, fontsize=7.2, fontweight="bold",
                    ha="center", va="center", color="white", zorder=6)
            value = node_scores.get(name, {}).get("r21")
            if value is not None:
                ax.text(x, y - 0.095, f"{value * 100:+.0f}%", fontsize=6.9,
                        ha="center", va="top", color=c["muted"])
    ax.text(0.50, 0.73, "leader → follower · number = down-day lead weight",
            fontsize=7.2, color=c["muted"], ha="center", va="bottom")


    # ---- 3. Score ------------------------------------------------------
    ax = axes[1][0]
    heading(ax, "3 · SCORE EACH STOCK", "Leader-weighted 21-session return", title_size=12.8)
    ax.text(0.05, 0.68, r"$score_j = \dfrac{\sum_i w_{ij}\, r^{21}_i}{\sum_i w_{ij}}$",
            fontsize=11.5, color=c["text"], va="top")
    scores = example["scores"][:8]
    bar_ax = ax.inset_axes([0.30, 0.03, 0.66, 0.40])
    y = np.arange(len(scores))
    values = np.array([row["score"] * 100 for row in scores])
    colors = [c["red"] if row["picked"] else c["slate"] for row in scores]
    bar_ax.barh(y, values, color=colors, height=0.62)
    bar_ax.set_yticks(y, [row["name"] for row in scores], fontsize=7.0)
    bar_ax.invert_yaxis()
    bar_ax.set_xlim(0, max(values) * 1.18 if len(values) else 1)
    bar_ax.set_xticks([])
    bar_ax.tick_params(axis="y", length=0, pad=1)
    bar_ax.set_facecolor(c["panel2"])
    for spine in bar_ax.spines.values():
        spine.set_color(c["edge"])
        spine.set_linewidth(0.8)

    for yi, value in zip(y, values):
        bar_ax.text(value + (max(values) * 0.02 if len(values) else 0), yi,
                    f"{value:.1f}", va="center", fontsize=6.5, color=c["text"])

    # ---- 4. Portfolio --------------------------------------------------
    ax = axes[1][1]
    heading(ax, "4 · EQUAL-WEIGHT TOP-10", "Buy the highest scores", title_size=13.2)
    ax.text(0.05, 0.70, "outside GSB-2 windows", fontsize=9.8,
            color=c["muted"], va="top")
    left = picks[:5]
    right = picks[5:]
    for i, name in enumerate(left):
        ax.text(0.06, 0.57 - i * 0.078, f"{name}", fontsize=11.2,
                fontweight="bold", color=c["text"])
    for i, name in enumerate(right):
        ax.text(0.47, 0.57 - i * 0.078, f"{name}", fontsize=11.2,
                fontweight="bold", color=c["text"])
    ax.text(0.06, 0.07,
            "weekly rebalance · 21-session hold\n20 bps round trip · gap sleeve only",
            fontsize=8.8, color=c["muted"], va="bottom", linespacing=1.3)
    ax.text(0.97, 0.07, f"example\n{example['date']}", fontsize=7.8,
            color=c["faint"], ha="right", va="bottom", linespacing=1.2)

    fig.text(
        0.045, 0.025,
        "Illustrative example from the point-in-time universe · peer momentum is exploratory, not a validated alpha.",
        fontsize=8.8, color=c["faint"], va="bottom",
    )
    _save(fig, path)


def make_concept(c: dict, path: Path) -> None:
    """The method in four visual steps, as a two-column card grid (portrait canvas)."""
    prices = load_prices()

    w, h, y0 = 3.45, 3.00, 1.38
    k = 1.35
    card_w, card_h = w * k, h * k
    gap = 0.45
    width = 0.40 * 2 + 2 * card_w + gap
    header_h, footer_h, row_gap = 1.6, 1.1, 0.40
    height = header_h + 2 * card_h + row_gap + footer_h
    fig = plt.figure(figsize=(width, height))
    bg = fig.add_axes([0, 0, 1, 1])
    bg.set_xlim(0, width)
    bg.set_ylim(0, height)
    bg.axis("off")

    bg.text(0.40, height - 0.45, "One Factor, Two Conditions, One Action",
            fontsize=24, fontweight="bold", va="top")
    bg.text(
        0.40, height - 1.05,
        "GSB-2 watches cross-asset stress, then SPY's 20-day average: "
        "stress → reclaim → buy → hold 12 months.",
        fontsize=12.5, color=c["muted"], va="top",
    )
    bg.text(width - 0.40, height - 0.45, "GSB-2 = graph stress buy, v2",
            ha="right", fontsize=11, color=c["red"], fontweight="bold", va="top")

    x0s = [0.45, 4.35, 8.25, 12.15]
    accents = [c["blue"], c["rose"], c["red"], c["blue"]]
    numbers = [1, 2, 3, 4]
    kickers = ["Assets", "Factor", "Stress", "Trigger + action"]
    titles = ["15 assets", "One common factor", "Wait for stress", "Buy the turn"]

    cards = []
    for i, (x0, accent, number, kicker, title) in enumerate(zip(x0s, accents, numbers, kickers, titles)):
        col, row = i % 2, i // 2
        left = 0.40 + col * (card_w + gap)
        bottom = footer_h + (1 - row) * (card_h + row_gap)
        cax = fig.add_axes([left / width, bottom / height, card_w / width, card_h / height])
        cax.set_xlim(x0, x0 + w)
        cax.set_ylim(y0, y0 + h)
        cax.axis("off")
        cards.append(cax)
        cax.add_patch(FancyBboxPatch(
            (x0, y0), w, h,
            boxstyle="round,pad=0.02,rounding_size=0.12",
            facecolor=c["panel2"], edgecolor=c["edge"], linewidth=1.1, zorder=1,
        ))
        cax.plot([x0 + 0.18, x0 + w - 0.18], [y0 + h - 0.055] * 2,
                 color=accent, lw=2.2, solid_capstyle="round", zorder=2)
        cax.add_patch(plt.Circle((x0 + 0.30, y0 + h - 0.30), 0.155,
                                 facecolor=accent, edgecolor="none", zorder=3))
        cax.text(x0 + 0.30, y0 + h - 0.305, str(number), ha="center", va="center",
                 fontsize=12.5, fontweight="bold", color=c["bg"], zorder=4)
        cax.text(x0 + 0.55, y0 + h - 0.30, kicker.upper(), ha="left", va="center",
                 fontsize=10.5, fontweight="bold", color=accent, zorder=4)
        cax.text(x0 + 0.22, y0 + h - 0.60, title, ha="left", va="top",
                 fontsize=15.5, fontweight="bold", zorder=4)

    # 1. Assets: three small clusters, no edges.
    ax = cards[0]
    x0 = x0s[0]
    equity_x = x0 + 0.58 + np.arange(5) * 0.30
    ax.scatter(equity_x, [3.33] * 5, s=155, color=c["blue"],
               edgecolors=c["panel"], linewidths=1.2, zorder=4)
    ax.scatter(equity_x, [3.03] * 5, s=155, color=c["blue"],
               edgecolors=c["panel"], linewidths=1.2, zorder=4)
    ax.scatter([x0 + 2.18] * 2, [3.33, 3.03], s=155, color=c["rose"],
               edgecolors=c["panel"], linewidths=1.2, zorder=4)
    ax.scatter([x0 + 2.73] * 3, [3.41, 3.11, 2.81], s=155, color=c["red"],
               edgecolors=c["panel"], linewidths=1.2, zorder=4)

    for label, color, x in [
        ("Equity", c["blue"], x0 + 0.45),
        ("Credit", c["rose"], x0 + 1.22),
        ("Rates / gold / USD", c["red"], x0 + 2.10),
    ]:
        ax.text(x, 2.60, "●", color=color, fontsize=11, va="center")
        ax.text(x + 0.16, 2.60, label, color=c["muted"], fontsize=8.2, va="center")

    ax.text(x0 + 0.22, 2.08, "10 equity sectors · 2 credit",
            fontsize=9.6, color=c["muted"])
    ax.text(x0 + 0.22, 1.80, "3 rates / gold / USD assets",
            fontsize=9.0, color=c["muted"])
    ax.text(x0 + 0.22, 1.52, "One cross-asset panel, not stock picking.",
            fontsize=9.0, color=c["faint"])

    # 2. Factor: a donut showing the common factor's share.
    ax = cards[1]
    x0 = x0s[1]
    cx, cy, radius, ring = x0 + w / 2, 3.02, 0.57, 0.23
    theta = 0.39 * 360
    ax.add_patch(Wedge((cx, cy), radius, 90, 90 + theta, width=ring,
                       facecolor=c["blue"], edgecolor="none", zorder=3))
    ax.add_patch(Wedge((cx, cy), radius, 90 + theta, 450, width=ring,
                       facecolor=c["edge"], edgecolor="none", zorder=3))
    ax.text(cx, cy + 0.03, "39%", ha="center", va="center",
            fontsize=17, fontweight="bold", zorder=4)
    ax.text(cx, cy - 0.18, "one factor", ha="center", va="center",
            fontsize=8.2, color=c["muted"], zorder=4)

    ax.text(x0 + 0.22, 2.08, "Absorption ratio = λ₁ / Σλᵢ",
            fontsize=9.4, color=c["muted"])
    ax.text(x0 + 0.22, 1.80, "39% of 15-asset variance, 126 sessions",
            fontsize=9.0, color=c["muted"])
    ax.text(x0 + 0.22, 1.52, "Kritzman et al. 2011 · 6.7% = independent",
            fontsize=9.0, color=c["faint"])

    # 3. Stress: a thermometer with a top-decile marker.
    ax = cards[2]
    x0 = x0s[2]
    cx = x0 + w / 2
    tube_w = 0.24
    tube_bottom, tube_top = 2.45, 3.48
    ax.add_patch(FancyBboxPatch(
        (cx - tube_w / 2 - 0.04, 3.33), tube_w + 0.08, 0.19,
        boxstyle="round,pad=0,rounding_size=0.05",
        facecolor=c["red"], alpha=0.10, edgecolor="none", zorder=1,
    ))
    ax.add_patch(FancyBboxPatch(
        (cx - tube_w / 2, tube_bottom), tube_w, tube_top - tube_bottom,
        boxstyle="round,pad=0.01,rounding_size=0.12",
        facecolor=c["panel"], edgecolor=c["edge"], linewidth=1.1, zorder=2,
    ))
    fill_top = tube_bottom + 0.96 * (tube_top - tube_bottom)
    ax.add_patch(FancyBboxPatch(
        (cx - tube_w / 2 + 0.035, tube_bottom + 0.03),
        tube_w - 0.07, fill_top - tube_bottom - 0.03,
        boxstyle="round,pad=0,rounding_size=0.09",
        facecolor=c["red"], alpha=0.85, edgecolor="none", zorder=3,
    ))
    ax.add_patch(plt.Circle((cx, tube_bottom - 0.02), 0.16,
                            facecolor=c["red"], edgecolor=c["panel"],
                            linewidth=1.6, zorder=4))
    line90 = tube_bottom + 0.90 * (tube_top - tube_bottom)
    ax.plot([cx - 0.20, cx + 0.20], [line90, line90],
            color=c["red"], lw=1.2, linestyle="--", zorder=5)
    ax.text(cx + 0.24, line90, "90th pct", fontsize=8.0,
            color=c["red"], va="center", fontweight="bold")

    ax.text(x0 + 0.22, 2.08, "Stress: AR in top 10% of past 2 years",
            fontsize=9.4, color=c["muted"])
    ax.text(x0 + 0.22, 1.80, "or VIX ≥ 30, CBOE's 30-day implied vol.",
            fontsize=9.0, color=c["muted"])
    ax.text(x0 + 0.22, 1.52, "VIX is published, not calculated here.",
            fontsize=9.0, color=c["faint"])

    # 4. Trigger and action: a small 2020 SPY path with the reclaim marked.
    ax = cards[3]
    x0 = x0s[3]
    window = prices.loc["2020-02-01":"2021-04-30"]
    series = window["SPY"]
    moving_average = prices["SPY"].rolling(20).mean().loc[window.index]
    xa, xb = x0 + 0.26, x0 + w - 0.26
    ya, yb = 2.48, 3.46
    low, high = float(series.min()), float(series.max())
    pad = (high - low) * 0.06

    def map_x(date):
        span = (window.index[-1] - window.index[0]).days
        return np.interp((date - window.index[0]).days, [0, span], [xa, xb])

    def map_y(value):
        return ya + (value - low + pad) / (high - low + 2 * pad) * (yb - ya)

    stress_start, stress_end = pd.Timestamp("2020-02-27"), pd.Timestamp("2020-05-26")
    ax.fill_between(
        [map_x(stress_start), map_x(stress_end)], [ya, ya], [yb, yb],
        color=c["red"], alpha=0.10, lw=0, zorder=1,
    )
    ax.plot([map_x(d) for d in window.index],
            [map_y(v) for v in series], color=c["text"], lw=1.5, zorder=3)
    ax.plot([map_x(d) for d in window.index],
            [map_y(v) for v in moving_average], color=c["blue"], lw=1.2, zorder=2)

    entry_date = pd.Timestamp("2020-04-07")
    exit_date = pd.Timestamp("2021-04-08")
    ex, ey = map_x(entry_date), map_y(float(prices.loc[entry_date, "SPY"]))
    bx = map_x(exit_date)
    ax.plot([ex, ex], [ya, ey], color=c["red"], lw=0.9,
            linestyle=":", alpha=0.7, zorder=2)
    ax.scatter([ex], [ey], marker="^", s=95, color=c["red"],
               edgecolors=c["panel"], linewidths=0.8, zorder=6)
    ax.plot([bx, bx], [ya, yb], color=c["red"], lw=0.8,
            linestyle=":", alpha=0.35, zorder=2)

    bracket_y = 3.52
    ax.annotate(
        "", xy=(bx, bracket_y), xytext=(ex, bracket_y),
        arrowprops=dict(arrowstyle="<->", color=c["red"], lw=1.1,
                        mutation_scale=9), zorder=4,
    )
    ax.text(xb, 2.36, "2020 example", ha="right", va="center",
            fontsize=7.6, color=c["faint"])

    ax.text(x0 + 0.22, 2.08, "SPY reclaims its 20-day average.",
            fontsize=9.4, color=c["muted"])
    ax.text(x0 + 0.22, 1.80, "20-day average = mean of last 20 closes.",
            fontsize=9.0, color=c["muted"])
    ax.text(x0 + 0.22, 1.52, "Buy next close · hold 252 sessions.",
            fontsize=9.0, color=c["faint"])

    # Rule strip and caveat.
    ax = bg
    ax.add_patch(FancyBboxPatch(
        (0.40, 0.50), width - 0.80, 0.36,
        boxstyle="round,pad=0.004,rounding_size=0.06",
        facecolor=c["panel2"], edgecolor=c["edge"], linewidth=1.0, zorder=1,
    ))
    ax.text(0.60, 0.68, "THE RULE", fontsize=10.5, fontweight="bold",
            color=c["red"], va="center")
    ax.text(
        2.35, 0.68,
        "stress (AR top 10% or VIX ≥ 30)   +   trigger (SPY back above its 20-day average)   "
        "→   buy next close · hold 252 sessions",
        fontsize=10.0, color=c["text"], va="center",
    )
    ax.text(0.45, 0.24,
            "Illustrative method · historical evidence, forward test open · not investment advice.",
            fontsize=8.6, color=c["faint"], va="bottom")

    _save(fig, path)


# ---------------------------------------------------------------------------
# Figure 1 — the method
# ---------------------------------------------------------------------------


def make_method(c: dict, path: Path) -> None:
    board = load_json("market_graph_buy_v2.json")
    prices = load_prices()
    cfg = board["config"]
    nodes = board["data"]["graph_nodes"]

    from market_graph import build_signal

    frame = build_signal(
        prices,
        window=cfg["window"],
        pct_window=cfg["pct_window"],
        pct_min_periods=cfg["pct_min_periods"],
        stress_pct=cfg["stress_pct"],
        vix_threshold=cfg["vix_threshold"],
        ma_window=cfg["ma_window"],
        dedup_days=cfg["dedup_days"],
    )

    # Latest first-component loadings on the same 126-session window the
    # report uses: returns through the prior session, not the signal session.
    log_returns = np.log(prices[nodes]).diff().values
    sample = log_returns[-cfg["window"] - 1:-1]
    centered = sample - sample.mean(axis=0)
    std = centered.std(axis=0, ddof=1)
    denominator = np.outer(std, std)
    corr = centered.T @ centered / max(1, sample.shape[0] - 1)
    np.divide(corr, denominator, out=corr, where=denominator > 0)
    corr = np.nan_to_num(corr)
    np.fill_diagonal(corr, 1.0)
    eigenvalues, eigenvectors = np.linalg.eigh(corr)
    loadings = eigenvectors[:, -1]
    if loadings.sum() < 0:
        loadings = -loadings
    absorption = float(eigenvalues[-1] / eigenvalues.sum())

    groups = [
        ("Equity (10)", nodes[:10], c["blue"]),
        ("Credit (2)", nodes[10:12], c["rose"]),
        ("Rates / gold / USD (3)", nodes[12:], c["red"]),
    ]
    colors = {name: color for _, members, color in groups for name in members}

    # ---- layout ---------------------------------------------------------
    fig = plt.figure(figsize=(POSTER_WIDTH, 15.5))
    grid = fig.add_gridspec(
        3, 1, height_ratios=[1.6, 1.0, 1.0],
        left=0.07, right=0.965, top=0.885, bottom=0.200,
        hspace=0.42,
    )

    fig.text(0.025, 0.972, "Stress First, Then Buy the Turn",
             fontsize=28, fontweight="bold", va="top")
    fig.text(
        0.025, 0.935,
        "A 15-asset cross-asset graph measures when markets move as one. "
        "When stress is high and SPY reclaims its 20-day average, deploy cash for 12 months.",
        fontsize=13.2, color=c["muted"], va="top",
    )
    fig.text(0.975, 0.962, "GSB-2 (graph stress buy, v2)  ·  62 signals  ·  2007–2026",
             ha="right", fontsize=11.5, color=c["red"], fontweight="bold", va="top")

    # ---- A. factor graph ------------------------------------------------
    ax = fig.add_subplot(grid[0, 0])
    ax.set_xlim(-1.78, 1.62)
    ax.set_ylim(-1.66, 1.34)
    ax.set_aspect("equal")
    ax.set_anchor("N")
    ax.axis("off")

    angles = {}
    for angle, name in zip(np.linspace(105, 255, 10), nodes[:10]):
        angles[name] = angle
    for angle, name in zip([25, 60], nodes[10:12]):
        angles[name] = angle
    for angle, name in zip([-15, -50, -85], nodes[12:]):
        angles[name] = angle

    xy = {
        name: (np.cos(np.deg2rad(a)), np.sin(np.deg2rad(a)))
        for name, a in angles.items()
    }

    max_load = float(np.abs(loadings).max())
    for name, loading in zip(nodes, loadings):
        x, y = xy[name]
        negative = loading < 0
        ax.plot(
            [0, x], [0, y],
            color=c["red"] if negative else c["slate"],
            alpha=0.42 if negative else 0.55,
            lw=0.6 + 3.2 * abs(loading) / max_load,
            linestyle="--" if negative else "-",
            solid_capstyle="round", zorder=1,
        )

    for name in nodes:
        x, y = xy[name]
        ax.scatter([x], [y], s=330, color=colors[name], edgecolors=c["panel"],
                   linewidths=1.5, zorder=3)
        lx, ly = 1.14 * x, 1.14 * y
        ha = "right" if lx < -0.15 else "left" if lx > 0.15 else "center"
        va = "bottom" if ly > 0.55 else "top" if ly < -0.55 else "center"
        ax.text(lx, ly, name, ha=ha, va=va, fontsize=9.8, zorder=4,
                path_effects=[pe.withStroke(linewidth=3.0, foreground=c["panel"])])

    hub = plt.Circle((0, 0), 0.30, facecolor=c["text"], edgecolor=c["panel"],
                     linewidth=2.0, zorder=5)
    ax.add_patch(hub)
    ax.text(0, 0.125, "1st factor", ha="center", va="center",
            fontsize=8.6, color=c["panel"], zorder=6)
    ax.text(0, -0.008, f"{absorption * 100:.0f}%", ha="center", va="center",
            fontsize=20, fontweight="bold", color=c["panel"], zorder=6)
    ax.text(0, -0.155, "of variance", ha="center", va="center",
            fontsize=8.0, color=c["panel"], zorder=6)

    for i, (label, _, color) in enumerate(groups):
        x = -1.66 + i * 1.02
        ax.text(x, -1.47, "●", color=color, fontsize=14, va="center", ha="left")
        ax.text(x + 0.18, -1.47, label, color=c["muted"], fontsize=9.2,
                va="center", ha="left")

    ax.text(0, -1.33,
            "Independent assets would give 6.7%. Dashed spoke: negative loading.",
            ha="center", va="center", fontsize=9.0, color=c["muted"])

    panel_title(
        ax, c, "1 · One Factor Ties All 15 Assets Together",
        "Absorption ratio = λ₁ / Σλᵢ over the 15-asset correlation matrix (126 sessions); "
        "λ₁ = 39% · Kritzman et al. (2011)",
        fontsize=15.5, subtitle_size=9.8,
    )

    # ---- B. stress history ---------------------------------------------
    ax = fig.add_subplot(grid[1, 0])
    percentile = frame["absorption_pct"] * 100
    for start, end in _merged_spans(frame["stress"].fillna(False), 45):
        ax.axvspan(start, end, color=c["red"], alpha=0.09, lw=0, zorder=0)
    ax.fill_between(frame.index, 0, percentile, color=c["blue"], alpha=0.06, lw=0)
    ax.plot(frame.index, percentile, color=c["blue"], lw=1.25, zorder=3)
    ax.axhline(cfg["stress_pct"] * 100, color=c["amber"], lw=1.1,
               linestyle="--", zorder=2)

    signals = frame[frame["signal"].fillna(False)]
    ax.scatter(signals.index, signals["absorption_pct"] * 100, s=22,
               color=c["orange"], edgecolors=c["panel"], linewidths=0.7, zorder=4)

    # SPY drawdown on the same 2007-2026 timeline (right axis), so the 2008
    # crash is visible instead of being flattened by a long growth axis.
    ax2 = ax.twinx()
    spy_dd = (prices["SPY"] / prices["SPY"].cummax() - 1.0) * 100.0
    ax2.plot(spy_dd.index, spy_dd, color=c["faint"], lw=1.1,
             linestyle="--", alpha=0.8, zorder=1)
    ax2.axhline(0, color=c["muted"], lw=0.6, alpha=0.5)
    ax2.set_ylim(-65, 5)
    ax2.set_ylabel("SPY drawdown (%)", fontsize=9, color=c["muted"])
    ax2.tick_params(labelsize=8, colors=c["muted"])
    ax2.spines["right"].set_color(c["edge"])
    ax2.spines["top"].set_visible(False)
    ax2.patch.set_visible(False)

    ax.set_ylim(0, 112)
    ax.set_yticks([0, 50, 100])
    ax.set_ylabel("2-year percentile (%)")
    ax.set_xlim(frame.index[0], frame.index[-1] + pd.Timedelta(days=10))
    ax.text(pd.Timestamp("2012-09-01"), cfg["stress_pct"] * 100 + 3.0,
            "90th pct", fontsize=9.0, color=c["red"], fontweight="bold",
            ha="left", va="bottom")

    for label, (start, end), offset_days in [
        ("2008 GFC", ("2008-09-01", "2009-06-30"), 70),
        ("COVID", ("2020-02-01", "2020-06-30"), 55),
        ("2022", ("2022-08-01", "2023-02-28"), 25),
    ]:
        segment = percentile.loc[start:end]
        peak = segment.idxmax()
        ax.annotate(
            label, xy=(peak, min(segment.max(), 100)),
            xytext=(peak + pd.Timedelta(days=offset_days), 106),
            fontsize=9.0, color=c["muted"], ha="left", va="center",
            arrowprops=dict(arrowstyle="-", color=c["muted"], lw=0.8,
                            shrinkA=0, shrinkB=3),
        )

    ax.xaxis.set_major_locator(mdates.YearLocator(3))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    panel_title(
        ax, c, "2 · Stress: One Factor Takes Over",
        "AR percentile vs trailing 2 years · stress = AR ≥ 90th pct or VIX ≥ 30 · "
        "red = buys · dashed = SPY drawdown (right)",
        fontsize=15.5, subtitle_size=9.8,
    )
    style_axis(ax, c)

    # ---- C. trigger example --------------------------------------------
    ax = fig.add_subplot(grid[2, 0])
    window_start, window_end = pd.Timestamp("2020-02-01"), pd.Timestamp("2021-06-30")
    window = prices.loc[window_start:window_end]
    moving_average = frame.loc[window_start:window_end, "ma"]

    for start, end in _merged_spans(frame["stress"].fillna(False), 45):
        start, end = max(start, window_start), min(end, window_end)
        if start < end:
            ax.axvspan(start, end, color=c["red"], alpha=0.10, lw=0, zorder=0)

    ax.plot(window.index, window["SPY"], color=c["text"], lw=1.8, zorder=3)
    ax.plot(moving_average.index, moving_average, color=c["blue"], lw=1.4, zorder=2)

    window_signals = frame.loc[window_start:window_end, "signal"].fillna(False)
    signal_dates = [
        d for d in window.index[window_signals] if d >= pd.Timestamp("2020-03-01")
    ]
    signal_date = signal_dates[0]
    entry_i = prices.index.get_loc(signal_date) + 1
    entry_date = prices.index[entry_i]
    exit_date = prices.index[min(entry_i + cfg["primary_horizon"], len(prices) - 1)]
    entry_price = float(prices["SPY"].iloc[entry_i])

    ax.axvline(entry_date, color=c["green"], lw=1.0, linestyle=":", alpha=0.7, zorder=1)
    ax.axvline(exit_date, color=c["green"], lw=1.0, linestyle=":", alpha=0.35, zorder=1)
    ax.scatter([entry_date], [entry_price], marker="^", s=190, color=c["red"],
               edgecolors=c["panel"], linewidths=1.4, zorder=6)
    ax.annotate(
        "BUY\nnext close", xy=(entry_date, entry_price),
        xytext=(entry_date + pd.Timedelta(days=22), 205),
        fontsize=9.5, color=c["red"], fontweight="bold", ha="left", va="bottom",
        arrowprops=dict(arrowstyle="-|>", color=c["red"], lw=1.2,
                        mutation_scale=12, shrinkA=2, shrinkB=4),
    )

    bracket_y = 440
    ax.annotate(
        "", xy=(exit_date, bracket_y), xytext=(entry_date, bracket_y),
        arrowprops=dict(arrowstyle="<->", color=c["red"], lw=1.2,
                        mutation_scale=10), zorder=4,
    )
    ax.text(entry_date + (exit_date - entry_date) / 2, bracket_y + 6,
            "hold 252 sessions (12 months)", ha="center", va="bottom",
            fontsize=9.2, color=c["red"], fontweight="bold")

    ax.text(pd.Timestamp("2020-03-04"), 408, "stress on", fontsize=9.0,
            color=c["red"], fontweight="bold", ha="left", va="center")

    handles = [
        plt.Line2D([0], [0], color=c["text"], lw=1.8, label="SPY"),
        plt.Line2D([0], [0], color=c["blue"], lw=1.4, label="20-day average"),
    ]
    ax.legend(handles=handles, loc="lower right", frameon=False, fontsize=9.0,
              handlelength=1.8)

    ax.set_ylim(200, 470)
    ax.set_ylabel("SPY price")
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 4, 7, 10]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
    panel_title(
        ax, c, "3 · Trigger: Price Reclaims Its Average",
        "2020 example · red = stress episodes · buy the first close back above the 20-day average",
        fontsize=15.5, subtitle_size=9.8,
    )
    style_axis(ax, c)

    # ---- rule strip -----------------------------------------------------
    rule_box = FancyBboxPatch(
        (0.025, 0.082), 0.95, 0.095,
        boxstyle="round,pad=0.004,rounding_size=0.006",
        transform=fig.transFigure, facecolor=c["panel2"],
        edgecolor=c["edge"], linewidth=1.0, zorder=0,
    )
    fig.add_artist(rule_box)
    fig.text(0.037, 0.158, "RULE", fontsize=9.5, fontweight="bold",
             color=c["green"], va="center")
    fig.text(
        0.077, 0.158,
        "absorption ratio ≥ 90th percentile of its past 2 years (or VIX ≥ 30)   AND   "
        "SPY closes above its 20-day average   →   buy next close · hold 252 sessions",
        fontsize=10.2, color=c["text"], va="center",
    )
    fig.text(0.037, 0.126, "ABSORPTION RATIO", fontsize=8.6, fontweight="bold",
             color=c["green"], va="center")
    fig.text(
        0.170, 0.126,
        "= λ₁ / Σλᵢ of the 15-asset correlation matrix of daily log returns over 126 sessions "
        "(Kritzman et al., 2011).",
        fontsize=8.8, color=c["text"], va="center",
    )
    fig.text(0.037, 0.099, "VIX", fontsize=8.6, fontweight="bold",
             color=c["green"], va="center")
    fig.text(
        0.077, 0.099,
        "= CBOE's 30-day implied S&P 500 volatility, a published index.  "
        "20-day average = mean of the last 20 closes.",
        fontsize=8.8, color=c["text"], va="center",
    )

    fig.text(
        0.025, 0.060,
        "62 signals, 2007–2026 · the 2020 path is an illustration, not the average · "
        "retrospective sample, holdout inspected · a cash-deployment overlay, not a stand-alone "
        "strategy · not investment advice.",
        fontsize=8.8, color=c["faint"], va="bottom",
    )

    _save(fig, path)


# ---------------------------------------------------------------------------
# Figure 2 — the outcome
# ---------------------------------------------------------------------------


def make_result(c: dict, path: Path) -> None:
    board = load_json("market_graph_buy_v2.json")
    prices = load_prices()
    episodes = gsb_episodes(board["events"], prices)
    curves = strategy_curves(prices, board["events"])
    bh, comb = curves["buy_hold"], curves["combined"]
    index = curves["signal_index"]
    n_ep = len(episodes)

    # Short, large text: one result line, plain legends, one caveat.
    fig = plt.figure(figsize=(9.0, 12.8))
    grid = fig.add_gridspec(
        2, 1, height_ratios=[1.05, 1.0],
        left=0.110, right=0.965, top=0.815, bottom=0.130, hspace=0.45,
    )
    fig.text(0.055, 0.975, "GSB-2 vs SPY, 2007–2026",
             fontsize=30, fontweight="bold", va="top")
    fig.text(
        0.055, 0.925,
        f"GSB-2 + trend: {pct(comb['cagr'])}/yr, worst fall {pct(comb['max_dd'], 0)}"
        f"      ·      SPY: {pct(bh['cagr'])}/yr, {pct(bh['max_dd'], 0)}",
        fontsize=16.5, color=c["text"], va="top",
    )
    status = board.get("current_status", {})
    fig.text(
        0.055, 0.878,
        f"Data through {board['data']['end']} · current state: "
        f"{str(status.get('state', '—')).replace('_', ' ')} · "
        f"{board['data']['rows']:,} cross-asset sessions",
        fontsize=12.5, color=c["muted"], va="top",
    )

    # A. What $10,000 became ----------------------------------------------
    start = 10_000.0
    spy_value = bh["curve"] * start
    comb_value = comb["curve"] * start
    ax = fig.add_subplot(grid[0, 0])
    ax.fill_between(comb_value.index, spy_value, comb_value,
                    color=c["green"], alpha=0.12, lw=0, zorder=2)
    ax.plot(spy_value.index, spy_value, color=c["slate"], lw=2.0, zorder=3)
    ax.plot(comb_value.index, comb_value, color=c["green"], lw=2.8, zorder=4)
    for y, series, color, name in [
        (0.97, comb_value, c["green"], "GSB-2 + trend"),
        (0.89, spy_value, c["slate"], "SPY"),
    ]:
        ax.text(
            0.03, y, f"{name}: ${float(series.iloc[-1]):,.0f}",
            transform=ax.transAxes, fontsize=16, fontweight="bold",
            color=color, va="top", zorder=7,
        )
    ax.set_ylim(0, float(max(spy_value.max(), comb_value.max())) * 1.10)
    ax.yaxis.set_major_formatter(
        matplotlib.ticker.FuncFormatter(
            lambda v, _: "$0" if v == 0 else f"${v / 1000:,.0f}k"
        )
    )
    ax.xaxis.set_major_locator(mdates.YearLocator(3))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_xlim(index[0], index[-1] + pd.Timedelta(days=30))
    ax.set_ylabel("Value of $10,000", fontsize=15)
    ax.set_xlabel("Year", fontsize=14, labelpad=4)
    panel_title(ax, c, "How the Methods Perform on a Market Slice",
                "five-tranche average · band = tranche range",
                fontsize=22, pad=38, subtitle_size=9.5)
    style_axis(ax, c, grid_axis="y")
    ax.tick_params(labelsize=14)

    # B. Paired double bars: 12 months before and after each buy -----------
    ax = fig.add_subplot(grid[1, 0])
    x = np.arange(n_ep)
    before = episodes["prior252"].to_numpy() * 100
    after = episodes["r252"].to_numpy() * 100
    width = 0.36
    ax.bar(x - width / 2, before, width, color=c["slate"], zorder=3,
           label="Before")
    ax.bar(x + width / 2, after, width, color=c["green"], zorder=3,
           label="After")

    def signed(v: float) -> str:
        if abs(v) < 0.5:
            return "0%"
        return f"{v:+.0f}%"

    for xi, b, a in zip(x, before, after):
        ax.text(xi - width / 2, b + (1.2 if b >= 0 else -1.2), signed(b),
                ha="center", va="bottom" if b >= 0 else "top", fontsize=12.5, color=c["muted"])
        ax.text(xi + width / 2, a + (1.2 if a >= 0 else -1.2), signed(a),
                ha="center", va="bottom" if a >= 0 else "top", fontsize=13, fontweight="bold")
    ax.axhline(0, color=c["muted"], lw=0.9)
    ax.set_xticks(x)
    ax.set_xticklabels([day.strftime("%b %y") for day in episodes["start"]],
                       fontsize=13)
    ax.set_ylim(min(before.min(), 0) - 11, max(before.max(), after.max()) + 22)
    ax.set_ylabel("SPY return (%)", fontsize=15)
    ax.legend(loc="upper center", frameon=False, fontsize=15, ncol=2)
    panel_title(
        ax, c, "SPY 12 Months Before and After Each Buy", "",
        fontsize=22, pad=18,
    )
    style_axis(ax, c)
    ax.tick_params(labelsize=14)

    fig.text(
        0.055, 0.040,
        "In-sample · cash earns 0%, 10 bps per switch · not investment advice.",
        fontsize=12.5, color=c["faint"], va="bottom",
    )

    _save(fig, path)


# ---------------------------------------------------------------------------
# Figure 2 — GSB-2 + peer momentum
# ---------------------------------------------------------------------------


def load_peer_periods() -> pd.DataFrame:
    path = DEMO / "peer_vs_existing_periods.csv"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} is missing; run `make peer-compare` to rebuild the peer series"
        )
    frame = pd.read_csv(path, parse_dates=["date"]).sort_values("date")
    return frame.reset_index(drop=True)


def _offset_curves(frame: pd.DataFrame, column: str) -> list[pd.Series]:
    start = frame["date"].min()
    curves = []
    for offset in range(5):
        block = frame[(frame["grid"] // 5) % 5 == offset].sort_values("date")
        if len(block) < 10:
            continue
        equity = 10_000.0 * np.cumprod(1.0 + block[column].to_numpy(float))
        series = pd.Series(equity, index=pd.DatetimeIndex(block["date"]))
        series.loc[start] = 10_000.0
        series = series.sort_index().resample("ME").last().ffill()
        curves.append(series)
    if not curves:
        return []
    common = curves[0].index
    for series in curves[1:]:
        common = common.intersection(series.index)
    return [series.loc[common] for series in curves]


def _average_equity(frame: pd.DataFrame, column: str) -> pd.Series:
    curves = _offset_curves(frame, column)
    if not curves:
        return pd.Series(dtype=float)
    return pd.concat(curves, axis=1).mean(axis=1)


def _max_drawdown(series: pd.Series) -> float:
    return float((series / series.cummax() - 1.0).min())


def _offset_stats(frame: pd.DataFrame, column: str) -> dict:
    """Mean final, CAGR, vol, Sharpe and maxDD across the five weekly offsets."""
    finals, vols, sharpes, drawdowns = [], [], [], []
    for offset in range(5):
        block = frame[(frame["grid"] // 5) % 5 == offset].sort_values("date")
        sample = block[column].dropna().to_numpy(float)
        if len(sample) < 10:
            continue
        finals.append(10_000.0 * float(np.prod(1.0 + sample)))
        vols.append(float(sample.std(ddof=1) * np.sqrt(252 / 25)))
        sharpes.append(float(sample.mean() / sample.std(ddof=1) * np.sqrt(252 / 25)))
        wealth = np.cumprod(1.0 + sample)
        peaks = np.maximum.accumulate(np.r_[1.0, wealth])[1:]
        drawdowns.append(float((wealth / peaks - 1.0).min()))
    years = (frame["date"].max() - frame["date"].min()).days / 365.25
    mean_final = float(np.mean(finals))
    return {
        "mean_final": mean_final,
        "cagr": (mean_final / 10_000.0) ** (1.0 / years) - 1.0,
        "vol": float(np.mean(vols)),
        "sharpe": float(np.mean(sharpes)),
        "dd": float(np.mean(drawdowns)),
    }


def make_method_menu(c: dict, path: Path) -> None:
    """Poster visual: the method baseline, risk-controlled switch, and the return-max switch."""
    payload = load_json("method_menu.json")
    methods = payload["methods"]
    benchmarks = payload["benchmarks"]
    colors = {
        "full": "#f05245",
        "v2": "#c53030",
        "final": "#a8a29e",
        "spy_grid": "#64748b",
        "spy_daily": "#94a3b8",
    }
    default = payload.get("default", "v2")
    plotted_methods = [row for row in methods if row["key"] != "final"]

    fig = plt.figure(figsize=(11.2, 9.8))
    grid = fig.add_gridspec(
        2, 2, width_ratios=[1.02, 0.98], height_ratios=[1.0, 1.0],
        left=0.165, right=0.975, top=0.800, bottom=0.160,
        wspace=0.30, hspace=0.58,
    )
    fig.text(0.04, 0.965, "Two Switch Allocations vs SPY",
             fontsize=25, fontweight="bold", va="top")
    fig.text(
        0.04, 0.918,
        "GSB-2 timing + rebound event sleeve. Only the switch allocation changes. "
        "The method baseline is in the table only.",
        fontsize=11.4, color=c["muted"], va="top",
    )
    fig.text(
        0.04, 0.895,
        "No leverage; 20 bps; five-tranche mean. Risk panels show the average and "
        "the worst-offset drawdown.",
        fontsize=11.4, color=c["muted"], va="top",
    )

    # A. Mean final value bars.
    ax = fig.add_subplot(grid[:, 0])
    rows = plotted_methods + benchmarks
    y = np.arange(len(rows))
    values = [row["final"] for row in rows]
    bar_colors = [colors.get(row["key"], c["slate"]) for row in rows]
    bars = ax.barh(y, values, color=bar_colors, height=0.62, zorder=3)
    ax.invert_yaxis()

    def bar_label(row: dict) -> str:
        if row["key"] == "v2":
            return "Risk-controlled switch\n(0.5% margin + 18% vol)"
        if row["key"] == "full":
            return "Return-max switch\n(no margin or vol cap)"
        return row["name"]

    ax.set_yticks(y, [bar_label(row) for row in rows], fontsize=10.5)
    ax.xaxis.set_major_formatter(
        matplotlib.ticker.FuncFormatter(lambda v, _: f"${v / 1000:,.0f}k")
    )
    ax.set_xlim(0, max(values) * 1.22)
    ax.grid(axis="x", color=c["grid"], linewidth=1)
    ax.set_axisbelow(True)
    for bar, row, value in zip(bars, rows, values):
        ax.text(value + max(values) * 0.015, bar.get_y() + bar.get_height() / 2,
                f"${value:,.0f}", va="center", fontsize=10.0,
                color=c["text"], fontweight="bold" if row["key"] == default else "normal")
        if row["key"] == default:
            ax.text(value * 0.03, bar.get_y() + bar.get_height() / 2,
                    "DEFAULT", va="center", fontsize=9.2, fontweight="bold",
                    color="#ffffff", zorder=5)
    panel_title(ax, c, "Mean Final Value of $10,000", "", fontsize=18, pad=16)
    style_axis(ax, c, grid_axis="x")

    # B and C. The same risk/return map with two drawdown reads.
    def risk_panel(ax, key: str, title: str) -> None:
        # SPY daily is a continuous buy-and-hold benchmark: its drawdown is the
        # full-period daily max, not an offset average. Show it in the average
        # panel only; the worst-offset panel stays strictly offset-based.
        points = plotted_methods + [row for row in benchmarks if row["key"] == "spy_grid"]
        if key == "maxdd":
            points += [row for row in benchmarks if row["key"] == "spy_daily"]
        xs = [row.get(key, row["maxdd"]) * 100 for row in points]
        ys = [row["cagr"] * 100 for row in points]
        span_x = max(xs) - min(xs)
        span_y = max(ys) - min(ys)
        ax.set_xlim(min(xs) - span_x * 0.10, max(xs) + span_x * 0.18)
        ax.set_ylim(min(ys) - span_y * 0.08, max(ys) + span_y * 0.18)
        short = {
            "v2": "Risk-controlled\nswitch",
            "full": "Return-max\nswitch",
            "spy_grid": "SPY same-grid",
            "spy_daily": "SPY daily (daily DD)",
        }
        for row, x, yv in zip(points, xs, ys):
            color = colors.get(row["key"], c["slate"])
            marker = "s" if row["key"].startswith("spy") else "o"
            size = 90 + (row["final"] / 1000.0) ** 1.20
            if row["key"] == default:
                ax.scatter([x], [yv], s=size + 170, facecolors="none",
                           edgecolors=color, linewidths=2.2, zorder=3)
            ax.scatter([x], [yv], s=size, color=color, marker=marker,
                       edgecolors=c["panel"], linewidths=1.2, zorder=4)
            label = short.get(row["key"], row["name"])
            if row["key"] == default:
                ax.annotate(label, (x, yv), xytext=(-8, 6), ha="right",
                            textcoords="offset points", fontsize=8.6,
                            color=c["text"], fontweight="bold")
            else:
                # Stagger labels outside the large markers in the narrow
                # right-hand panels.
                offsets = {
                    "full": (20, 4),
                    "spy_grid": (16, 4),
                    "spy_daily": (16, 4),
                }
                ax.annotate(label, (x, yv), xytext=offsets.get(row["key"], (8, 5)),
                            textcoords="offset points", fontsize=8.6,
                            color=c["text"])
        ax.set_ylabel("CAGR (%)", fontsize=11)
        if key == "maxdd":
            ax.set_xlabel("Average Max Drawdown (%)", fontsize=10.5, labelpad=4)
        ax.xaxis.set_major_formatter(
            matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f}%")
        )
        ax.grid(color=c["grid"], linewidth=1)
        ax.set_axisbelow(True)
        # Keep the panel title clear of the subtitle; the definition lives in
        # the figure footnote instead.
        ax.set_title(title, loc="left", pad=12, fontsize=16)
        style_axis(ax, c)
        ax.annotate("better →", xy=(0.98, 0.95), xycoords="axes fraction",
                    ha="right", fontsize=9.5, color=c["muted"])

    ax = fig.add_subplot(grid[0, 1])
    risk_panel(ax, "maxdd", "The Balance Between Risk and Return")

    ax = fig.add_subplot(grid[1, 1])
    risk_panel(ax, "worst_maxdd", "Worst-Offset Max Drawdown")

    fig.text(
        0.04, 0.108,
        "Risk-controlled switch is the default: best Sharpe and the only allocation that cuts the "
        "worst-offset drawdown (−26.5% vs −53.9%).",
        fontsize=9.4, color=c["faint"], va="bottom",
    )
    fig.text(
        0.04, 0.079,
        "Return-max switch: aggressive research upper bound, highest CAGR in-sample.",
        fontsize=9.4, color=c["faint"], va="bottom",
    )
    fig.text(
        0.04, 0.058,
        "Risk-controlled switch: 0.5% margin + 18% vol target. Baseline: table only.",
        fontsize=9.4, color=c["faint"], va="bottom",
    )
    fig.text(
        0.04, 0.037,
        "Mean of five weekly offsets. Average = mean of the five per-offset max drawdowns; "
        "worst = worst of the five.",
        fontsize=9.4, color=c["faint"], va="bottom",
    )
    fig.text(
        0.04, 0.016,
        "SPY daily is a buy-and-hold benchmark; its drawdown is the full-period daily max, "
        "not an offset average. Historical, not a forward test.",
        fontsize=9.4, color=c["faint"], va="bottom",
    )
    _save(fig, path)


def _circular_layout(names: list[str], first: str, second: str) -> dict[str, tuple[float, float]]:
    """Place the highlighted pair first, then the rest of the graph around a ring."""
    rest = [name for name in names if name not in (first, second)]
    order = [first, second] + rest
    n = len(order)
    pos: dict[str, tuple[float, float]] = {}
    for i, name in enumerate(order):
        angle = np.pi / 2.0 - 2.0 * np.pi * i / n
        pos[name] = (0.85 * np.cos(angle), 0.85 * np.sin(angle))
    return pos


def _settled_peer_sample(date: str = "2026-07-01", horizon: int = 21,
                         top_n: int = 5) -> dict:
    """A historical peer-momentum snapshot whose 21-session outcome is known."""
    import panel

    explorer = load_json("lead_lag_explorer.json")
    snapshot = next((row for row in explorer["snapshots"] if row["date"] == date), None)
    if snapshot is None:
        return {}
    scores = {node["id"]: node.get("score") for node in snapshot["nodes"]}
    data = panel.load_market_data(include_outcomes=True)
    prices = data["prices"]
    stamp = pd.Timestamp(date)
    prior = prices.index[prices.index <= stamp]
    if not len(prior):
        return {}
    entry_i = prices.index.get_loc(prior[-1]) + 1
    if entry_i + horizon >= len(prices):
        return {}
    def _actual(name: str) -> float | None:
        if name not in prices.columns:
            return None
        start = prices[name].iloc[entry_i]
        end = prices[name].iloc[entry_i + horizon]
        if not (np.isfinite(start) and np.isfinite(end) and start > 0):
            return None
        return float(end / start - 1.0)

    rows = []
    all_actuals = []
    for name in snapshot["picks"]:
        actual = _actual(name)
        if actual is None:
            continue
        all_actuals.append(actual)
        score = scores.get(name)
        if score is not None:
            rows.append({"name": name, "score": float(score), "actual": actual})
    rows.sort(key=lambda row: row["score"], reverse=True)
    rows = rows[:top_n]
    if not rows or not all_actuals:
        return {}
    import frequent_signal as fs
    from head_pit_eval import load_dollar_volume

    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = load_dollar_volume(prices)
    universe = fs._universe(
        prices.index.get_loc(prior[-1]), prices, data["members"], logret, dollar_volume
    ) or []
    universe_actuals = [value for name in universe if (value := _actual(name)) is not None]
    return {
        "date": date,
        "entry": str(prices.index[entry_i].date()),
        "settle": str(prices.index[entry_i + horizon].date()),
        "rows": rows,
        "mean": float(np.mean([row["actual"] for row in rows])),
        "hit": int(sum(row["actual"] > 0 for row in rows)),
        "all_mean": float(np.mean(all_actuals)),
        "all_hit": int(sum(value > 0 for value in all_actuals)),
        "all_n": len(all_actuals),
        "universe_mean": float(np.mean(universe_actuals)) if universe_actuals else np.nan,
        "universe_n": len(universe_actuals),
    }


def make_lead_lag_architecture(c: dict, path: Path) -> None:
    """Poster network: the example lead-lag graph and one concrete connection."""
    example = load_json("peer_method_example_2026-04-01.json")
    names = example["nodes"]
    edges = example["edges"]
    scores = example.get("node_scores", {})
    strengths = {row["name"]: row.get("out_strength", 0.0) for row in example.get("leaders", [])}
    pair = example["pair"]
    pair_source = pair["leader"]
    pair_target = pair["follower"]
    pos = _circular_layout(names, pair_source, pair_target)

    fig = plt.figure(figsize=(8.2, 6.8))
    fig.text(0.04, 0.955, "A Subset of The Lead-Lag Graph",
             fontsize=25, fontweight="bold", va="top")
    fig.text(
        0.04, 0.880,
        "Point-in-time top-200 · 126 sessions · downside edges "
        f"leader → follower · example {example['date']}",
        fontsize=12.0, color=c["muted"], va="top",
    )

    # Main network.
    ax = fig.add_axes([0.04, 0.06, 0.56, 0.775])
    ax.set_xlim(-1.12, 1.12)
    ax.set_ylim(-1.12, 1.12)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_facecolor(c["bg"])

    weights = np.array([edge["weight"] for edge in edges], dtype=float)
    w_min, w_max = float(weights.min()), float(weights.max())
    out_strength = {name: 0.0 for name in names}
    in_strength = {name: 0.0 for name in names}
    for edge in edges:
        out_strength[edge["leader"]] += float(edge["weight"])
        in_strength[edge["follower"]] += float(edge["weight"])
    for edge in edges:
        source, target = edge["leader"], edge["follower"]
        if source not in pos or target not in pos:
            continue
        x0, y0 = pos[source]
        x1, y1 = pos[target]
        highlighted = source == pair_source and target == pair_target
        width = 0.8 + 2.6 * (edge["weight"] - w_min) / max(w_max - w_min, 1e-9)
        color = c["text"] if highlighted else c["muted"]
        alpha = 0.90 if highlighted else 0.65
        ax.add_patch(FancyArrowPatch(
            (x0, y0), (x1, y1),
            arrowstyle="-|>", mutation_scale=10 if highlighted else 8,
            connectionstyle="arc3,rad=0.03",
            linewidth=width + (1.2 if highlighted else 0.0),
            color=color, alpha=alpha,
            shrinkA=16, shrinkB=18, zorder=3 if highlighted else 1,
        ))
    for name in names:
        if name not in pos:
            continue
        x, y = pos[name]
        is_leader = out_strength.get(name, 0.0) >= in_strength.get(name, 0.0)
        color = "#2b6cb0" if is_leader else c["orange"]
        is_example = name in (pair_source, pair_target)
        edgecolor = c["text"] if is_example else c["bg"]
        linewidth = 2.8 if is_example else 1.4
        strength = out_strength.get(name, 0.0) + in_strength.get(name, 0.0)
        size = 600 + min(1000.0, 55.0 * strength)
        if is_example:
            size += 260
            ax.scatter([x], [y], s=size + 220, facecolors="none",
                       edgecolors=c["text"], linewidths=2.0, alpha=0.35, zorder=2)
        ax.scatter([x], [y], s=size, color=color, edgecolors=edgecolor,
                   linewidths=linewidth, zorder=4)
        # Side nodes get left/right labels; top and bottom nodes get labels
        # above the marker so they do not collide with the legend.
        offset = 0.16
        if name in {"SPGI", "BSX"}:
            dx = -(x / max(np.hypot(x, y), 1e-6)) * 0.13
            dy = 0.0
            ha = "left" if dx >= 0 else "right"
            va = "center"
        elif abs(y) > 0.35:
            dx, dy, ha, va = 0.0, offset, "center", "bottom"
        else:
            dx = (x / max(np.hypot(x, y), 1e-6)) * offset
            dy = 0.0
            ha = "left" if dx >= 0 else "right"
            va = "center"
        ax.text(
            x + dx, y + dy, name, fontsize=12.5,
            fontweight="bold" if is_example else "normal",
            color=c["text"], ha=ha, va=va, zorder=5,
            path_effects=[pe.withStroke(linewidth=3.0, foreground=c["bg"])],
        )

    # Legend and reading note.
    for x, (label, color) in zip(
        (-1.02, -0.42, 0.18),
        (("leader", "#2b6cb0"), ("follower", c["orange"]),
         ("example (bold outline)", c["text"])),
    ):
        ax.scatter([x], [-1.01], s=80, color=color, edgecolors=c["bg"],
                   linewidths=1.0, zorder=5)
        ax.text(x + 0.06, -1.01, label, fontsize=11.5, color=c["muted"], va="center")
    ax.text(0.0, -1.10, "arrow = down-day link · width = weight",
            fontsize=11.5, color=c["muted"], ha="center", va="center")

    # Example callout.
    panel = fig.add_axes([0.63, 0.475, 0.32, 0.31])
    panel.set_xlim(0, 1)
    panel.set_ylim(0, 1)
    panel.axis("off")
    panel.add_patch(FancyBboxPatch(
        (0.0, 0.0), 1.0, 1.0,
        boxstyle="round,pad=0.012,rounding_size=0.025",
        facecolor=c["panel2"], edgecolor=c["edge"], linewidth=1.0,
    ))
    panel.text(0.06, 0.94, "EXAMPLE CONNECTION", fontsize=14.0,
               fontweight="bold", color=c["red"], va="top")
    panel.text(0.06, 0.80, f"{pair_source} down day →", fontsize=15.5,
               fontweight="bold", color=c["text"], va="top")
    panel.text(0.06, 0.67, f"{pair_target} next day", fontsize=15.5,
               fontweight="bold", color=c["text"], va="top")
    panel.text(0.06, 0.53,
               f"lead weight  {pair['weight']:.2f} · {pair['n']} pairs",
               fontsize=14.0, color=c["text"], va="top")
    panel.text(0.06, 0.33,
               f"{pair_source} 21d  {scores[pair_source]['r21']*100:+.1f}%\n"
               f"{pair_target} 21d  {scores[pair_target]['r21']*100:+.1f}%",
               fontsize=14.0, color=c["text"], va="top", linespacing=1.4)

    # Settled sample: the same snapshot, 21 sessions later.
    sample = _settled_peer_sample(date=example["date"])
    table = fig.add_axes([0.63, 0.055, 0.32, 0.40])
    table.set_xlim(0, 1)
    table.set_ylim(0, 1)
    table.axis("off")
    table.add_patch(FancyBboxPatch(
        (0.0, 0.0), 1.0, 1.0,
        boxstyle="round,pad=0.012,rounding_size=0.025",
        facecolor=c["panel2"], edgecolor=c["edge"], linewidth=1.0,
    ))
    if sample:
        table.text(0.06, 0.93, "SETTLED SAMPLE · 21D",
                   fontsize=12.5, fontweight="bold", color=c["red"], va="top")
        table.text(0.06, 0.80, "top picks · score vs actual",
                   fontsize=13.0, color=c["muted"], va="top")
        table.text(0.06, 0.69, "ticker", fontsize=12.5, color=c["muted"], va="top")
        table.text(0.55, 0.69, "score", fontsize=12.5, color=c["muted"], va="top", ha="right")
        table.text(0.94, 0.69, "actual", fontsize=12.5, color=c["muted"], va="top", ha="right")
        step = 0.085 if len(sample["rows"]) <= 4 else 0.07
        for i, row in enumerate(sample["rows"]):
            y = 0.57 - i * step
            table.text(0.06, y, row["name"], fontsize=13.5, fontweight="bold",
                       color=c["text"], va="top")
            table.text(0.55, y, f"{row['score']:+.2f}", fontsize=13.5,
                       color=c["text"], va="top", ha="right")
            table.text(0.94, y, f"{row['actual']*100:+.1f}%", fontsize=13.5,
                       color=c["positive"] if row["actual"] > 0 else c["muted"],
                       va="top", ha="right")
        table.text(0.06, 0.01,
                   f"top-10 {sample['all_mean']*100:+.1f}% ({sample['all_hit']}/{sample['all_n']})\n"
                   f"universe {sample['universe_mean']*100:+.1f}% ({sample['universe_n']})",
                   fontsize=13.5, color=c["text"], va="bottom", linespacing=1.3)

    fig.text(
        0.045, 0.008,
        f"Illustrative snapshot · {example['n_edges']} edges · "
        f"{len(edges)} shown among {len(names)} nodes · exploratory, not a validated alpha.",
        fontsize=10.5, color=c["faint"], va="bottom",
    )
    _save(fig, path)


def make_equations(c: dict, path: Path) -> None:
    """Figure 8: the method's core equations, sized for poster reading."""
    fig = plt.figure(figsize=(11.0, 8.8))
    grid = fig.add_gridspec(
        3, 2, left=0.055, right=0.965, top=0.855, bottom=0.070,
        width_ratios=[1.0, 1.0], height_ratios=[1.05, 1.05, 1.15],
        wspace=0.14, hspace=0.22,
    )
    absorption = fig.add_subplot(grid[0, 0])
    vix = fig.add_subplot(grid[0, 1])
    momentum = fig.add_subplot(grid[1, 0])
    peer = fig.add_subplot(grid[1, 1])
    leadlag = fig.add_subplot(grid[2, :])
    for ax in (absorption, vix, momentum, peer, leadlag):
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.axis("off")

    fig.text(0.05, 0.965, "The Equations Behind the Method",
             fontsize=25, fontweight="bold", va="top")
    fig.text(
        0.05, 0.920,
        "Absorption, fear, momentum, the downside lead-lag edge, and the peer score.",
        fontsize=11.5, color=c["muted"], va="top",
    )

    def block(ax, title: str, equation: str, note: str, *,
              eq_size: float = 14.0, note_size: float = 10.4,
              eq_y: float = 0.70, note_y: float = 0.38) -> None:
        ax.text(0.0, 0.99, title, fontsize=16.0, fontweight="bold",
                color=c["text"], va="top")
        ax.text(0.0, eq_y, equation, fontsize=eq_size,
                color=c["text"], va="top")
        ax.text(0.0, note_y, note, fontsize=note_size,
                color=c["muted"], va="top", linespacing=1.45)

    # Absorption ratio: equation on the left, definitions beside it.
    absorption.text(0.0, 0.99, "Absorption Ratio", fontsize=16.0,
                    fontweight="bold", color=c["text"], va="top")
    absorption.text(
        0.0, 0.70,
        r"$AR_t=\dfrac{\lambda_{\max}(C_t)}{\Sigma_{i=1}^{N}\lambda_i(C_t)}$",
        fontsize=14.0, color=c["text"], va="top",
    )
    absorption.text(
        0.35, 0.72,
        "$C_t$: 15-asset return correlations, last 126 sessions.\n"
        "$\\lambda_{\\max}$: biggest eigenvalue (the main common factor).\n"
        "The denominator adds all 15 eigenvalues.\n"
        "Independent assets: AR = 1/15 ≈ 6.7%.\n"
        "High AR = one factor dominating.",
        fontsize=10.2, color=c["muted"], va="top", linespacing=1.45,
    )

    block(
        vix,
        "VIX (Fear Gauge)",
        r"$VIX_t=100\sqrt{\sigma^2_{\mathrm{implied}}(t,t+30)}$",
        "CBOE's 30-day expected S&P 500 volatility, read from\n"
        "the published close. Stress when VIX ≥ 30. Buy only\n"
        "after SPY closes above its 20-day average.",
    )

    block(
        momentum,
        "Momentum (126−21)",
        r"$\mathrm{Mom}_{i,t}=\dfrac{P_{i,t-21}}{P_{i,t-126}}-1,"
        r"\qquad z_{i,t}=\dfrac{\mathrm{Mom}_{i,t}}{\sigma^{(63)}_{i,t}}$",
        "Mom = price 21 sessions ago / price 126 sessions ago − 1.\n"
        "z = Mom / 63-day volatility. Buy the top 10, max 2 per sector.",
        note_y=0.33,
    )

    block(
        peer,
        "Peer Score",
        r"$\text{Score}_j=\dfrac{\sum_{\text{leaders}}"
        r"\text{weight}\times\text{leader return}}"
        r"{\sum_{\text{leaders}}\text{weight}}$",
        "Weight = A from step 2; leader return = 21-session return.\n"
        "Score = weighted average of a follower's leaders' returns.",
        eq_size=13.0,
        note_y=0.25,
    )

    # Downside lead-lag edge: two readable steps side by side.
    leadlag.text(0.0, 0.99, "Downside Lead-Lag Edge", fontsize=16.0,
                 fontweight="bold", color=c["text"], va="top")
    leadlag.plot([0.50, 0.50], [0.30, 0.63], color=c["faint"], lw=0.8)

    leadlag.text(0.0, 0.73, "1 · Down-day link", fontsize=12.5,
                 fontweight="bold", color=c["text"], va="top")
    leadlag.text(
        0.0, 0.47,
        r"$\mathrm{Link}_{i\to j}^{(\text{lag})}=\mathrm{corr}\left("
        r"\genfrac{}{}{0}{}{\text{leader return}_{t-\text{lag}}}"
        r"{\text{follower return}_{t}}\right)$",
        fontsize=14.0, color=c["text"], va="top",
    )
    leadlag.text(
        0.0, 0.25,
        "Leader i, follower j, lag = 1–3 days.\n"
        "Use only days when leader i fell.",
        fontsize=10.4, color=c["muted"], va="top", linespacing=1.45,
    )

    leadlag.text(0.52, 0.73, "2 · Keep strong one-way links", fontsize=12.5,
                 fontweight="bold", color=c["text"], va="top")
    leadlag.text(
        0.52, 0.47,
        r"$A_{j,i}=\mathrm{Link}^{*}_{i\to j}\quad\mathrm{if}\quad"
        r"\mathrm{Link}^{*}_{i\to j}>\mathrm{Link}^{*}_{j\to i}+0.05"
        r"\ \mathrm{and}\ t^{*}>2.5$",
        fontsize=13.0, color=c["text"], va="top",
    )
    leadlag.text(
        0.52, 0.25,
        "A = link weight. Link* = best of lags 1–3; t* = its t-stat.\n"
        "Keep the top 3 per follower; otherwise 0.",
        fontsize=10.4, color=c["muted"], va="top", linespacing=1.45,
    )

    _save(fig, path)


def make_result_peer(c: dict, path: Path) -> None:
    """Figure 2: GSB-2 event sleeve + peer-momentum gap sleeve vs baseline."""
    periods = load_peer_periods()
    tertiary_frame = pd.read_csv(DEMO / "peer_tertiary_inputs.csv", parse_dates=["date"])
    tertiary = _average_equity(tertiary_frame, "tertiary_final_current_net")

    # Benchmarks and axes in this figure use darker neutrals than the theme
    # defaults so the two SPY lines stay readable at poster size.
    spy_daily_color = "#4f403d"
    spy_grid_color = "#6b5854"
    axis_color = c["faint"]
    axis_grid = "#dcc6bf"

    # Sleeve-momentum switch: on gap dates hold whichever of peer or
    # risk-adjusted momentum has the stronger trailing two-period return.
    # GSB event dates keep the rebound sleeve.
    peer_sleeve = tertiary_frame["peer_current_net"].astype(float)
    momentum_sleeve = tertiary_frame["momentum_risk_long_cap_net"].astype(float)
    switch_to_momentum = (
        momentum_sleeve.rolling(2).mean() > peer_sleeve.rolling(2).mean() + 0.005
    ).shift(1).fillna(False)
    raw_switch = pd.Series(
        np.where(
            tertiary_frame["state"] == "gsb",
            tertiary_frame["existing_net"].astype(float),
            np.where(switch_to_momentum, momentum_sleeve, peer_sleeve),
        ),
        index=tertiary_frame.index,
    )
    vol = raw_switch.rolling(6).std() * np.sqrt(12)
    scale = (0.18 / vol).clip(0.0, 1.0).shift(1).fillna(1.0)
    tertiary_frame["production_v2_net"] = raw_switch * scale

    # The return-max switch is the same 2-period rule without the margin or vol
    # target; it is the return-maximizing allocation in the method menu.
    full_to_momentum = (
        momentum_sleeve.rolling(2).mean() > peer_sleeve.rolling(2).mean()
    ).shift(1).fillna(False)
    full_raw = pd.Series(
        np.where(
            tertiary_frame["state"] == "gsb",
            tertiary_frame["existing_net"].astype(float),
            np.where(full_to_momentum, momentum_sleeve, peer_sleeve),
        ),
        index=tertiary_frame.index,
    )
    tertiary_frame["full_switch_net"] = full_raw

    switch_curve = _average_equity(tertiary_frame, "production_v2_net")
    switch_stats = _offset_stats(tertiary_frame, "production_v2_net")
    full_curve = _average_equity(tertiary_frame, "full_switch_net")
    full_stats = _offset_stats(tertiary_frame, "full_switch_net")
    v2_curves = _offset_curves(tertiary_frame, "production_v2_net")
    v2_low = pd.concat(v2_curves, axis=1).min(axis=1) if v2_curves else None
    v2_high = pd.concat(v2_curves, axis=1).max(axis=1) if v2_curves else None
    spy_grid_curve = _average_equity(tertiary_frame, "spy_return")
    spy_grid_stats = _offset_stats(tertiary_frame, "spy_return")

    prices = load_prices()
    start = periods["date"].min()
    end = tertiary.index[-1]
    spy_prices = prices["SPY"].dropna()
    spy_base = float(spy_prices.reindex([start], method="ffill").iloc[0])
    spy_curve = (
        10_000.0 * spy_prices / spy_base
    ).resample("ME").last().reindex(tertiary.index).ffill()
    years = max(0.1, (end - start).days / 365.25)
    cagr = {name: (series.iloc[-1] / 10_000.0) ** (1.0 / years) - 1.0
            for name, series in (("tertiary", tertiary), ("spy", spy_curve))}
    full_cagr = (full_stats["mean_final"] / 10_000.0) ** (1.0 / years) - 1.0

    fig = plt.figure(figsize=(6.4, 10.0))
    grid = fig.add_gridspec(
        2, 1, height_ratios=[1.35, 0.65],
        left=0.118, right=0.965, top=0.740, bottom=0.130, hspace=0.55,
    )
    fig.text(0.055, 0.975, "GSB-2 + Gap-Sleeve Allocations",
             fontsize=25, fontweight="bold", va="top")
    fig.text(
        0.055, 0.930,
        "RISK CONTROL = 0.5% margin + 18% vol target · RETURN-MAX = no cap.",
        fontsize=10.6, color=c["text"], va="top",
    )
    fig.text(
        0.055, 0.908,
        "SPY daily and SPY same-grid are benchmarks. GSB events use rebound.",
        fontsize=10.6, color=c["text"], va="top",
    )
    fig.text(
        0.055, 0.884,
        "Gap dates: peer or risk-adjusted momentum, whichever is stronger",
        fontsize=8.9, color=c["muted"], va="top",
    )
    fig.text(
        0.055, 0.866,
        "over trailing 2 periods. Momentum: 126-21 / 63d vol, max 2/sector.",
        fontsize=8.9, color=c["muted"], va="top",
    )
    fig.text(
        0.055, 0.848,
        "Peer: downside lead-lag top-10.",
        fontsize=8.9, color=c["muted"], va="top",
    )

    ax = fig.add_subplot(grid[0, 0])
    ax.plot(spy_curve.index, spy_curve, color=spy_daily_color, lw=1.5, ls="--", zorder=2)
    ax.plot(spy_grid_curve.index, spy_grid_curve, color=spy_grid_color, lw=1.5, ls=":", zorder=3)
    ax.plot(full_curve.index, full_curve, color=c["orange"], lw=2.1, zorder=4)
    if v2_low is not None and v2_high is not None:
        ax.fill_between(switch_curve.index, v2_low.reindex(switch_curve.index).ffill(),
                        v2_high.reindex(switch_curve.index).ffill(),
                        color=c["red"], alpha=0.10, linewidth=0, zorder=1)
    ax.plot(switch_curve.index, switch_curve, color=c["red"], lw=2.8, zorder=5)

    # Compact stats block inside the plot so the figure stays narrow.
    stats = [
        ("RETURN-MAX", full_stats["mean_final"], full_cagr, c["orange"]),
        ("RISK CONTROL", switch_stats["mean_final"], switch_stats["cagr"], c["red"]),
        ("SPY DAILY", spy_curve.iloc[-1], cagr["spy"], spy_daily_color),
        ("SPY GRID", spy_grid_stats["mean_final"], spy_grid_stats["cagr"], spy_grid_color),
    ]
    for i, (label, value, year_value, color) in enumerate(stats):
        col = i % 2
        row = i // 2
        ax.text(
            0.02 + col * 0.50, 0.96 - row * 0.17,
            f"{label}\n${value:,.0f} · {pct(year_value)}/yr",
            transform=ax.transAxes, ha="left", va="top",
            fontsize=12.5, fontweight="bold", color=color, zorder=8,
            bbox=dict(facecolor=c["bg"], edgecolor="none", alpha=0.88, pad=1.6),
        )
    y_max = float(max(
        switch_curve.max(), full_curve.max(),
        spy_curve.max(), spy_grid_curve.max(),
    ))
    if v2_high is not None:
        y_max = max(y_max, float(v2_high.max()))
    ax.set_ylim(0, y_max * 1.10)
    ax.yaxis.set_major_formatter(
        matplotlib.ticker.FuncFormatter(lambda v, _: "$0" if v == 0 else f"${v / 1000:,.0f}k")
    )
    ax.xaxis.set_major_locator(mdates.YearLocator(2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_xlim(tertiary.index[0], end + pd.Timedelta(days=30))
    ax.set_ylabel("Value of $10,000", fontsize=15)
    ax.set_xlabel("Year", fontsize=14, labelpad=4)
    panel_title(ax, c, "How the Methods Perform on a Market Slice",
                "", fontsize=18, pad=14)
    style_axis(ax, c, grid_axis="y")
    for side in ("left", "bottom"):
        ax.spines[side].set_color(axis_color)
    ax.grid(axis="y", color=axis_grid, alpha=0.9, linewidth=0.8)
    ax.tick_params(labelsize=13)

    ax = fig.add_subplot(grid[1, 0])
    spy_year = spy_curve.resample("YE").last().pct_change().dropna()
    switch_year = switch_curve.resample("YE").last().pct_change().dropna()
    years_index = spy_year.index.intersection(switch_year.index)
    spy_year = spy_year.reindex(years_index)
    switch_year = switch_year.reindex(years_index)
    x = np.arange(len(years_index))
    width = 0.36
    ax.bar(x - width / 2, spy_year.to_numpy() * 100, width,
           color=c["faint"], zorder=3, label="SPY")
    ax.bar(x + width / 2, switch_year.to_numpy() * 100, width,
           color=c["red"], zorder=3, label="Risk-controlled switch")
    ax.axhline(0, color=c["muted"], lw=0.9)
    ax.set_xticks(x[::2])
    ax.set_xticklabels([d.strftime("%Y") for d in years_index[::2]], fontsize=11)
    year_values = np.concatenate([spy_year.to_numpy(), switch_year.to_numpy()]) * 100
    ax.set_ylim(year_values.min() - 2.0, year_values.max() * 1.22)
    ax.set_ylabel("Calendar-year net return (%)", fontsize=14)
    ax.legend(loc="upper left", frameon=False, fontsize=13, ncol=2)
    panel_title(
        ax, c,
        "Calendar-Year Net Return",
        "", fontsize=16, pad=12,
    )
    style_axis(ax, c)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(axis_color)
    ax.grid(axis="y", color=axis_grid, alpha=0.9, linewidth=0.8)
    ax.tick_params(labelsize=12)

    fig.text(
        0.055, 0.050,
        f"{periods['date'].min().date()} → {periods['date'].max().date()} · "
        f"month-end {tertiary.index[-1].date()}",
        fontsize=9.4, color=c["faint"], va="bottom",
    )
    fig.text(
        0.055, 0.033,
        "Five-tranche mean; band = risk-controlled range.",
        fontsize=9.4, color=c["faint"], va="bottom",
    )
    fig.text(
        0.055, 0.016,
        "No leverage · historical, not a forward test.",
        fontsize=9.4, color=c["faint"], va="bottom",
    )
    _save(fig, path)


# ---------------------------------------------------------------------------
# Figure 3 — robustness
# ---------------------------------------------------------------------------


def make_robustness(c: dict, path: Path) -> None:
    board = load_json("market_graph_buy_v2.json")
    grid = board["sensitivity"]
    summary = board["summary"]["all"]

    excess = np.array([row["excess252"] for row in grid["rows"]]) * 100

    fig = plt.figure(figsize=(POSTER_WIDTH, 13.5))
    spec = fig.add_gridspec(
        2, 1, height_ratios=[1.0, 1.0],
        left=0.075, right=0.960, top=0.865, bottom=0.175, hspace=0.42,
    )
    fig.text(0.060, 0.965, "Robust, Not One Lucky Threshold",
             fontsize=25, fontweight="bold", va="top")
    fig.text(
        0.060, 0.925,
        f"{grid['combos']} parameter combinations across stress, VIX and moving-average settings",
        fontsize=12.5, color=c["muted"], va="top",
    )

    # A. Grid histogram ---------------------------------------------------
    ax = fig.add_subplot(spec[0, 0])
    bins = np.arange(0, np.ceil(excess.max()) + 1.5, 1.0)
    ax.hist(excess, bins=bins, color=c["blue"], alpha=0.82,
            edgecolor=c["panel"], linewidth=0.8, zorder=3)
    ax.axvline(0, color=c["muted"], lw=1.0)
    ax.axvline(np.median(excess), color=c["red"], lw=1.6, linestyle="--", zorder=4)
    ax.text(np.median(excess) - 0.35, ax.get_ylim()[1] * 0.86,
            f"median\n{pct(np.median(excess) / 100)}",
            ha="right", va="top", fontsize=9.5, color=c["red"], fontweight="bold")
    ax.set_xlabel("12-month excess return (%)")
    ax.set_ylabel("parameter settings")
    panel_title(
        ax, c, "All 48 Settings Point the Same Way",
        f"{int((excess > 0).sum())}/{len(excess)} positive · range {pct(excess.min() / 100)} to {pct(excess.max() / 100)}",
    )
    style_axis(ax, c)

    # B. Non-overlapping check -------------------------------------------
    ax = fig.add_subplot(spec[1, 0])
    h63 = summary["h63"]["non_overlapping"]
    h252 = summary["h252"]["non_overlapping"]
    labels = ["63 sessions", "252 sessions"]
    values = [h63["mean"] * 100, h252["mean"] * 100]
    hits = [h63["hit"] * 100, h252["hit"] * 100]
    counts = [h63["n"], h252["n"]]
    bars = ax.bar(labels, values, color=[c["blue"], c["red"]], width=0.55, zorder=3)
    for bar, value, hit, n in zip(bars, values, hits, counts):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.7,
                f"{value:+.1f}%", ha="center", va="bottom",
                fontsize=13, fontweight="bold")
        ax.text(bar.get_x() + bar.get_width() / 2, value + 2.1,
                f"{hit:.0f}% hit · {n} events", ha="center", va="bottom",
                fontsize=9.5, color=c["muted"])
    ax.set_ylim(0, 21)
    ax.set_ylabel("Mean forward return (%)")
    panel_title(
        ax, c, "One Event per Window",
        f"Non-overlapping read · 252d t {h252['t']:.2f}, p {h252['p']:.3f}",
    )
    style_axis(ax, c)

    fig.text(
        0.060, 0.036,
        f"{grid['positive_excess63']:.0%} of the 48 settings are positive at 63 sessions and "
        f"{grid['positive_excess252']:.0%} at 252 sessions. Retrospective sample; the clean test is the "
        "append-only forward ledger. Gap-sleeve tertiary is tested separately in fig4. Not investment advice.",
        fontsize=9.3, color=c["faint"], va="bottom",
    )

    _save(fig, path)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    global OUTPUT_DPI
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--only",
        choices=["concept", "network", "method", "result", "robustness", "recommend", "menu", "equations", "all"],
        default="all",
    )
    parser.add_argument("--theme", choices=sorted(THEMES), default="magma")
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument(
        "--dpi", type=int, default=OUTPUT_DPI,
        help=f"output resolution for raster figures (default {OUTPUT_DPI})",
    )
    args = parser.parse_args()

    OUTPUT_DPI = args.dpi

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    c = apply_theme(args.theme)

    jobs = [
        ("concept", "fig0_method.png", make_peer_method),
        ("network", "fig7_lead_lag_architecture.png", make_lead_lag_architecture),
        ("method", "fig1_method.png", make_method),
        ("result", "fig2_result.png", make_result_peer),
        ("robustness", "fig3_robustness.png", make_robustness),
        ("recommend", "fig5_recommendation_pipeline.png", make_method_pipeline),
        ("menu", "fig6_method_menu.png", make_method_menu),
        ("equations", "fig8_equations.png", make_equations),
    ]
    for key, filename, func in jobs:
        if args.only not in (key, "all"):
            continue
        path = out / filename
        func(c, path)
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
