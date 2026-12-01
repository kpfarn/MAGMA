"""Presentation figure for the gap sleeve: cash, peer, and tertiary overlay.

Writes ``docs/figures/fig4_peer_gap.png``.  The figure intentionally excludes
the forward ledger; that is a next step.

Run from backend/:

    ../venv/bin/python presentation_figures.py
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "demo"
PRICES = ROOT / "data" / "external" / "market_graph_v1" / "prices.csv"
OUT = ROOT / "docs" / "figures" / "fig4_peer_gap.png"

COLORS = {
    "bg": "#ffffff",
    "text": "#1c1312",
    "muted": "#6b5a57",
    "faint": "#a8a29e",
    "accent": "#d64541",
    "accent2": "#ef8a84",
    "accent3": "#c53030",
    "control": "#d6cbc7",
    "grid": "#f4e7e2",
}
COST = 0.0020


def _final_value(frame: pd.DataFrame, column: str) -> float:
    values = frame[column].to_numpy(dtype=float)
    finals = []
    for offset in range(5):
        idx = [i for i, row in frame.iterrows() if (int(row.grid) // 5) % 5 == offset]
        if len(idx) < 10:
            continue
        finals.append(10_000.0 * float(np.prod(1.0 + values[idx])))
    return float(np.mean(finals))


def _avg_max_dd(frame: pd.DataFrame, column: str) -> float:
    values = frame[column].to_numpy(dtype=float)
    drawdowns = []
    for offset in range(5):
        idx = [i for i, row in frame.iterrows() if (int(row.grid) // 5) % 5 == offset]
        if len(idx) < 10:
            continue
        wealth = np.cumprod(1.0 + values[idx])
        peaks = np.maximum.accumulate(np.r_[1.0, wealth])[1:]
        drawdowns.append(float((wealth / peaks - 1.0).min()) * 100.0)
    return float(np.mean(drawdowns))


def _sleeve_switch(frame: pd.DataFrame) -> pd.Series:
    peer = frame["peer_current_net"].astype(float)
    momentum = frame["momentum_risk_long_cap_net"].astype(float)
    choose = (momentum.rolling(2).mean() > peer.rolling(2).mean() + 0.005).shift(1).fillna(False).to_numpy(bool)
    switch = frame["tertiary_final_current_net"].astype(float).copy()
    gap = (frame["state"] != "gsb").to_numpy(bool)
    switch[gap] = np.where(choose[gap], momentum[gap], peer[gap])
    vol = switch.rolling(6).std() * np.sqrt(12)
    scale = (0.18 / vol).clip(0.0, 1.0).shift(1).fillna(1.0)
    return switch * scale


def main() -> None:
    with open(DEMO / "peer_tertiary.json", encoding="utf-8") as handle:
        tertiary = json.load(handle)["results"]
    with open(DEMO / "peer_vs_existing.json", encoding="utf-8") as handle:
        existing_data = json.load(handle)["series"]
    frame = pd.read_csv(DEMO / "peer_tertiary_inputs.csv", parse_dates=["date"])
    frame["sleeve_switch_net"] = _sleeve_switch(frame)
    prices = pd.read_csv(PRICES, index_col=0, parse_dates=True)["SPY"].dropna()
    start = frame["date"].min()
    end = frame["date"].max()
    spy_base = float(prices.reindex([start], method="ffill").iloc[0])
    spy_end = float(prices.reindex([end], method="ffill").iloc[0])
    spy_value = 10_000.0 * spy_end / spy_base

    labels = [
        ("GSB+cash", _final_value(frame, "existing_net")),
        ("GSB+peer", _final_value(frame, "peer_current_net")),
        ("+ method baseline", _final_value(frame, "tertiary_final_current_net")),
        ("+ risk-controlled switch", _final_value(frame, "sleeve_switch_net")),
        ("SPY buy-and-hold", spy_value),
    ]
    colors = [COLORS["control"], COLORS["accent2"], COLORS["accent"], COLORS["accent3"], COLORS["faint"]]

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "figure.facecolor": COLORS["bg"],
        "axes.facecolor": COLORS["bg"],
        "axes.edgecolor": COLORS["grid"],
        "axes.labelcolor": COLORS["text"],
        "text.color": COLORS["text"],
        "xtick.color": COLORS["muted"],
        "ytick.color": COLORS["muted"],
    })
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.6), gridspec_kw={"width_ratios": [1.25, 0.9]})

    ax = axes[0]
    y = np.arange(len(labels))
    values = [value for _, value in labels]
    ax.barh(y, values, color=colors, height=0.62)
    ax.set_yticks(y, [label for label, _ in labels], fontsize=10)
    ax.invert_yaxis()
    ax.set_xlabel("Final value of $10,000", fontsize=9)
    ax.set_title("Final $10k", loc="left", fontsize=13, fontweight="bold")
    for yi, value in zip(y, values):
        ax.text(value + 900, yi, f"${value:,.0f}", va="center", fontsize=9.5, color=COLORS["text"])
    ax.set_xlim(0, max(values) * 1.18)
    ax.grid(axis="x", color=COLORS["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"${v / 1000:,.0f}k"))

    ax = axes[1]
    risk_labels = ["GSB+cash", "GSB+peer", "+ baseline", "+ risk-ctrl"]
    risk_values = [
        existing_data["existing_gsb_hold"]["absolute"]["max_drawdown_pct"],
        -abs(tertiary["peer_current"]["avg_max_dd_pct"]),
        -abs(tertiary["calm_mom_risk_long_cap_current_disp"]["avg_max_dd_pct"]),
        _avg_max_dd(frame, "sleeve_switch_net"),
    ]
    risk_colors = [COLORS["control"], COLORS["accent2"], COLORS["accent"], COLORS["accent3"]]
    x = np.arange(len(risk_labels))
    ax.bar(x, risk_values, color=risk_colors, width=0.62)
    ax.axhline(0, color=COLORS["muted"], linewidth=1)
    ax.set_xticks(x, risk_labels, fontsize=9)
    ax.set_ylabel("Average max drawdown (%)", fontsize=9)
    ax.set_title("Risk Cost", loc="left", fontsize=13, fontweight="bold")
    for xi, value in zip(x, risk_values):
        ax.text(xi, value - 1.1, f"{value:.1f}%", ha="center", va="top", fontsize=9, color=COLORS["text"])
    ax.set_ylim(min(risk_values) * 1.28, 3)
    ax.grid(axis="y", color=COLORS["grid"], linewidth=0.8)
    ax.set_axisbelow(True)

    fig.suptitle(
        "Gap Sleeve: Peer → Method Baseline → Risk-Controlled Switch",
        x=0.02, ha="left", fontsize=14, fontweight="bold", color=COLORS["text"],
    )
    fig.text(
        0.02, 0.070,
        "Historical, not a forward test. Method baseline = calm (SPY > 200d, VIX < 20) + low peer "
        "dispersion → 126-21 return / 63d vol, 252d history, max two names per sector; otherwise peer.",
        fontsize=7.4, color=COLORS["muted"], ha="left",
    )
    fig.text(
        0.02, 0.041,
        "Switch = gap dates choose peer or risk-adjusted momentum by trailing 2-period return; "
        "research prospect. GSB hold always rebound.",
        fontsize=7.4, color=COLORS["muted"], ha="left",
    )
    fig.text(
        0.02, 0.012,
        "Raw risk-adjusted without cap was \\$73.0k; raw plain momentum was \\$70.9k but its 2026 "
        "gain was 8/10 memory/semiconductors.",
        fontsize=7.4, color=COLORS["muted"], ha="left",
    )
    fig.tight_layout(rect=(0, 0.115, 1, 0.94))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=400, bbox_inches=None, facecolor=COLORS["bg"])
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
