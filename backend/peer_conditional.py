"""Conditional analysis: when does the peer-momentum gap sleeve win?

Reads ``peer_vs_existing_periods.csv`` and writes
``data/demo/peer_conditional.json`` / ``.md``.

The analysis is exploratory. Weekly 21-session observations overlap; the
conditional means are a description of where the historical sign lived, not a
new validated rule.

Run from backend/:

    ../venv/bin/python peer_conditional.py
"""

from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
PERIODS = os.path.join(DEMO, "peer_vs_existing_periods.csv")
PRICES = os.path.join(ROOT, "data", "external", "market_graph_v1", "prices.csv")
REPORT_JSON = os.path.join(DEMO, "peer_conditional.json")
REPORT_MD = os.path.join(DEMO, "peer_conditional.md")
PROTOCOL = "peer-conditional-v1"
COST = 0.0020


def load_frame() -> pd.DataFrame:
    periods = pd.read_csv(PERIODS, parse_dates=["date"])
    prices = pd.read_csv(PRICES, index_col=0, parse_dates=True)
    spy = prices["SPY"]
    vix = prices["VIX"]
    conditions = pd.DataFrame({
        "date": spy.index,
        "above200": spy > spy.rolling(200, min_periods=150).mean(),
        "dd252": spy / spy.rolling(252, min_periods=150).max() - 1.0,
        "vix": vix,
        "vix_pct": vix.rolling(504, min_periods=126).rank(pct=True),
        "spy63": spy.pct_change(63),
        "spy252": spy.pct_change(252),
        "rv21": np.log(spy).diff().rolling(21).std() * np.sqrt(252) * 100.0,
    })
    frame = periods.merge(conditions, on="date", how="left")
    frame["peer_ex_spy"] = frame["peer_net"] - frame["spy_return"]
    frame["peer_ex_existing"] = frame["peer_net"] - frame["existing_net"]
    return frame


def stats(frame: pd.DataFrame) -> dict:
    if frame.empty:
        return {"n": 0}
    return {
        "n": int(len(frame)),
        "peer_excess_spy_pct": round(100 * float(frame["peer_ex_spy"].mean()), 3),
        "hit_vs_spy": round(float((frame["peer_ex_spy"] > 0).mean()), 3),
        "peer_mean_pct": round(100 * float(frame["peer_net"].mean()), 3),
    }


def rule_returns(frame: pd.DataFrame, rule: str) -> np.ndarray:
    out = []
    for row in frame.itertuples(index=False):
        if row.state == "gsb":
            out.append(row.peer_net)
            continue
        calm = bool(row.above200) and bool(row.vix < 20)
        stress = not calm
        if rule == "peer":
            out.append(row.peer_net)
        elif rule == "calm_spy":
            out.append((row.spy_return - COST) if calm else row.peer_net)
        elif rule == "calm_cash":
            out.append(0.0 if calm else row.peer_net)
        elif rule == "stress_spy":
            out.append((row.spy_return - COST) if stress else row.peer_net)
        elif rule == "peer_spy_50":
            out.append(0.5 * row.peer_net + 0.5 * (row.spy_return - COST))
        elif rule == "always_spy":
            out.append(row.spy_return - COST)
        else:
            raise ValueError(rule)
    return np.array(out, dtype=float)


def final_values(frame: pd.DataFrame, rule: str) -> dict:
    returns = rule_returns(frame, rule)
    finals = []
    for offset in range(5):
        idx = [i for i, row in frame.iterrows() if (int(row.grid) // 5) % 5 == offset]
        if len(idx) < 10:
            continue
        finals.append(10_000.0 * float(np.prod(1.0 + returns[idx])))
    finals = np.array(finals)
    years = (frame["date"].max() - frame["date"].min()).days / 365.25
    return {
        "mean_final": round(float(finals.mean()), 0),
        "min_final": round(float(finals.min()), 0),
        "max_final": round(float(finals.max()), 0),
        "mean_21d_pct": round(100 * float(returns.mean()), 3),
        "cagr_pct": round(100 * ((float(finals.mean()) / 10_000.0) ** (1.0 / years) - 1.0), 2),
    }


def build() -> dict:
    frame = load_frame()
    gap = frame[frame["state"] == "gap"].copy()
    conditional = {
        "spy_above_200d": {
            "true": stats(gap[gap["above200"] == True]),
            "false": stats(gap[gap["above200"] == False]),
        },
        "vix_buckets": {
            "<15": stats(gap[gap["vix"] < 15]),
            "15-20": stats(gap[(gap["vix"] >= 15) & (gap["vix"] < 20)]),
            "20-25": stats(gap[(gap["vix"] >= 20) & (gap["vix"] < 25)]),
            "25-30": stats(gap[(gap["vix"] >= 25) & (gap["vix"] < 30)]),
            ">=30": stats(gap[gap["vix"] >= 30]),
        },
        "drawdown_buckets": {
            "<-20%": stats(gap[gap["dd252"] < -0.20]),
            "-20 to -10%": stats(gap[(gap["dd252"] >= -0.20) & (gap["dd252"] < -0.10)]),
            "-10 to -5%": stats(gap[(gap["dd252"] >= -0.10) & (gap["dd252"] < -0.05)]),
            ">-5%": stats(gap[gap["dd252"] >= -0.05]),
        },
        "spy_63d": {
            "positive": stats(gap[gap["spy63"] > 0]),
            "negative": stats(gap[gap["spy63"] <= 0]),
        },
        "combined": {
            "up & VIX<20": stats(gap[(gap["above200"] == True) & (gap["vix"] < 20)]),
            "up & VIX>=20": stats(gap[(gap["above200"] == True) & (gap["vix"] >= 20)]),
            "down & VIX<25": stats(gap[(gap["above200"] == False) & (gap["vix"] < 25)]),
            "down & VIX>=25": stats(gap[(gap["above200"] == False) & (gap["vix"] >= 25)]),
        },
        "by_year": {
            str(year): stats(group)
            for year, group in gap.groupby(gap["date"].dt.year)
        },
    }
    tertiary = {
        rule: final_values(frame, rule)
        for rule in ("peer", "calm_spy", "calm_cash", "stress_spy", "peer_spy_50", "always_spy")
    }
    return {
        "protocol": PROTOCOL,
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "data_end": str(frame["date"].max().date()),
        "gap_dates": int((frame["state"] == "gap").sum()),
        "gsb_dates": int((frame["state"] == "gsb").sum()),
        "conditional": conditional,
        "tertiary": tertiary,
    }


def markdown(payload: dict) -> str:
    c = payload["conditional"]
    lines = [
        "# When does peer momentum win?",
        "",
        f"Protocol `{PROTOCOL}` · generated {payload['generated_at']} · data through {payload['data_end']}.",
        "",
        "**Exploratory.** Weekly 21-session observations overlap. These are conditional "
        "descriptions, not a new validated rule. The peer sleeve is active on gap dates; "
        "GSB-2 hold dates use rebound.",
        "",
        f"Gap dates: {payload['gap_dates']} · GSB-2 hold dates: {payload['gsb_dates']}.",
        "",
        "## Peer minus SPY on gap dates",
        "",
        "| Condition | n | Mean excess / 21d | Hit vs SPY |",
        "|---|---:|---:|---:|",
    ]
    def add(label, row):
        if row.get("n"):
            lines.append(f"| {label} | {row['n']} | {row['peer_excess_spy_pct']:+.2f}% | {row['hit_vs_spy']:.0%} |")
    add("SPY above 200d", c["spy_above_200d"]["true"])
    add("SPY below 200d", c["spy_above_200d"]["false"])
    for key, row in c["vix_buckets"].items():
        add(f"VIX {key}", row)
    for key, row in c["drawdown_buckets"].items():
        add(f"Drawdown {key}", row)
    add("SPY 63d positive", c["spy_63d"]["positive"])
    add("SPY 63d negative", c["spy_63d"]["negative"])
    for key, row in c["combined"].items():
        add(key, row)

    lines.extend([
        "",
        "## By year",
        "",
        "| Year | n | Mean excess / 21d | Hit vs SPY |",
        "|---|---:|---:|---:|",
    ])
    for year, row in c["by_year"].items():
        if row.get("n"):
            lines.append(f"| {year} | {row['n']} | {row['peer_excess_spy_pct']:+.2f}% | {row['hit_vs_spy']:.0%} |")

    lines.extend([
        "",
        "## Tertiary allocation test",
        "",
        "Ten thousand dollars, GSB-2 hold unchanged, only the gap sleeve varied:",
        "",
        "| Gap rule | Mean final | Range | Mean / 21d | CAGR |",
        "|---|---:|---:|---:|---:|",
    ])
    for rule, row in payload["tertiary"].items():
        lines.append(
            f"| `{rule}` | ${row['mean_final']:,.0f} | ${row['min_final']:,.0f}–{row['max_final']:,.0f} | "
            f"{row['mean_21d_pct']:+.2f}% | {row['cagr_pct']:.2f}% |"
        )
    lines.extend([
        "",
        "`calm_spy` = use SPY when SPY > 200d and VIX < 20, peer otherwise. "
        "`stress_spy` = the reverse. The simple calm-regime SPY switch does **not** "
        "increase the final dollars; peer's 2025–26 gains occurred in calm conditions.",
        "",
        "## Read",
        "",
        "- Peer has its strongest edge when SPY is below its 200-day average, VIX is "
        "high, or the market is in a drawdown. In calm uptrends its edge over SPY is "
        "approximately zero.",
        "- The losing years are 2018, 2021, 2023 and 2024; the winning years are 2020, "
        "2025 and 2026, with smaller wins elsewhere.",
        "- A tertiary sleeve should therefore target the **calm-uptrend** hole with a "
        "genuinely different signal, not simply SPY: the blanket `calm_spy` switch "
        "lowers the final value.",
        "- Candidate tertiary ideas worth pre-registering: a signal-quality/dispersion "
        "gate on peer itself, a secondary GSB-2 (VIX 25) rebound event sleeve, or a "
        "sector/momentum sleeve tested only in the calm regime. Do not add all three.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    payload = build()
    with open(REPORT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)
    with open(REPORT_MD, "w", encoding="utf-8") as handle:
        handle.write(markdown(payload))
    print(f"wrote {REPORT_JSON}")
    print(f"wrote {REPORT_MD}")
    for rule, row in payload["tertiary"].items():
        print(f"  {rule:14s} ${row['mean_final']:,.0f}  mean21 {row['mean_21d_pct']:+.2f}%")


if __name__ == "__main__":
    main()
