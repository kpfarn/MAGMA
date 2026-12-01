"""Formal multiple-testing and cohort replication for risk-controlled switch.

Two questions:

1. After searching the no-leverage margin/vol-target grid, does the risk-controlled switch
   survive a White-style reality check and a deflated Sharpe?
2. Does the same switch rule replicate on the independent top-100 cohort?

Run from backend/::

    ../venv/bin/python v2_multiple_testing.py
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:
    import switch_verify as sv
    import robustness_lab as rl
    from sandbox_eval import deflated_sharpe
except ImportError:
    from . import switch_verify as sv
    from . import robustness_lab as rl
    from .sandbox_eval import deflated_sharpe

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
INPUTS = os.path.join(DEMO, "peer_tertiary_inputs.csv")
COHORT = os.path.join(DEMO, "peer_100_inputs.csv")
REPORT_JSON = os.path.join(DEMO, "v2_multiple_testing.json")
REPORT_MD = os.path.join(DEMO, "v2_multiple_testing.md")
BASE = "tertiary_final_current_net"
# 21-session returns on a 25-session tranche grid -> 252/25 periods per year.
PERIODS = 252.0 / 25.0
# Keep the original 12-period scaling for the 18% vol target.
VOL_PERIODS = 12.0
BLOCK = 6
N_BOOT = 2000
SEED = 20261204


def _metrics(frame: pd.DataFrame, series: pd.Series) -> dict:
    rows = []
    for offset in range(5):
        m = (frame["grid"] // 5) % 5 == offset
        values = series[m].astype(float).dropna().to_numpy()
        if len(values) < 5:
            continue
        equity = 10_000.0 * np.cumprod(1.0 + values)
        vol = values.std(ddof=1) * np.sqrt(PERIODS)
        rows.append((equity[-1], values.mean() * PERIODS / vol if vol > 0 else np.nan,
                     (equity / np.maximum.accumulate(equity) - 1.0).min()))
    a = np.array(rows)
    final = float(a[:, 0].mean())
    years = (frame["date"].max() - frame["date"].min()).days / 365.25
    return {
        "final": final,
        "total": final / 10_000.0 - 1.0,
        "cagr": (final / 10_000.0) ** (1.0 / years) - 1.0,
        "sharpe": float(a[:, 1].mean()),
        "maxdd": float(a[:, 2].mean()),
        "worst_maxdd": float(a[:, 2].min()),
        "mean21": float(series.mean()),
    }


def _build(frame: pd.DataFrame, margin: float, target: float) -> pd.Series:
    peer = frame["peer_current_net"].astype(float)
    momentum = frame["momentum_risk_long_cap_net"].astype(float)
    base = frame[BASE].astype(float)
    gap = frame["state"] != "gsb"
    choose = (
        momentum.rolling(2).mean() > peer.rolling(2).mean() + margin
    ).shift(1).fillna(False)
    raw = base.copy()
    raw[gap] = np.where(choose[gap], momentum[gap], peer[gap])
    vol = raw.rolling(6).std() * np.sqrt(VOL_PERIODS)
    scale = (target / vol).clip(0.0, 1.0).shift(1).fillna(1.0)
    return raw * scale


def _attach_final(frame: pd.DataFrame) -> pd.DataFrame:
    values = []
    for row in frame.itertuples(index=False):
        if row.state == "gsb":
            values.append(row.peer_current_net)
        elif (row.calm and pd.notna(row.dispersion_pct)
              and row.dispersion_pct < 0.5 and pd.notna(row.momentum_net)):
            values.append(
                row.momentum_risk_long_cap_net
                if pd.notna(row.momentum_risk_long_cap_net)
                else row.peer_current_net
            )
        else:
            values.append(row.peer_current_net)
    frame = frame.copy()
    frame[BASE] = values
    return frame


def _reality_check(excess: np.ndarray, v2_index: int) -> dict:
    """White-style max-statistic bootstrap on the excess matrix."""
    observed = float(np.nanmax(np.nanmean(excess, axis=0)))
    observed_v2 = float(np.nanmean(excess[:, v2_index]))
    rng = np.random.default_rng(SEED)
    n = len(excess)
    max_stats = []
    v2_stats = []
    for _ in range(N_BOOT):
        idx = sv._stationary_indices(n, BLOCK, rng)
        means = np.nanmean(excess[idx], axis=0)
        max_stats.append(float(np.nanmax(means)))
        v2_stats.append(float(means[v2_index]))
    max_stats = np.array(max_stats)
    v2_stats = np.array(v2_stats)
    return {
        "observed_max": observed,
        "p_max": float(np.mean(max_stats >= observed)),
        "p95_max": float(np.percentile(max_stats, 95)),
        "observed_v2": observed_v2,
        "p_v2": float(np.mean(v2_stats >= observed_v2)),
        "boot_n": N_BOOT,
    }


def markdown(payload: dict) -> str:
    v2 = payload["v2"]
    final = payload["final"]
    rc = payload["reality"]
    cohort = payload["cohort"]
    lines = [
        "# Risk-controlled switch — multiple testing and cohort replication",
        "",
        f"Protocol `v2-multiple-testing-v1` · generated {payload['generated_at']} · "
        f"data through {payload['data_end']}.",
        "",
        "## Headline",
        "",
        "| Method | Final $10k | Total | CAGR | Sharpe | Avg maxDD | Worst-offset DD | Mean / 21d |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        f"| Method baseline | ${final['final']:,.0f} | {final['total']*100:+.1f}% | "
        f"{final['cagr']*100:.1f}% | {final['sharpe']:.2f} | {final['maxdd']*100:+.1f}% | "
        f"{final['worst_maxdd']*100:+.1f}% | {final['mean21']*100:+.2f}% |",
        f"| Risk-controlled switch | ${v2['final']:,.0f} | {v2['total']*100:+.1f}% | "
        f"{v2['cagr']*100:.1f}% | {v2['sharpe']:.2f} | {v2['maxdd']*100:+.1f}% | "
        f"{v2['worst_maxdd']*100:+.1f}% | {v2['mean21']*100:+.2f}% |",
        "",
        "## Formal multiple testing",
        "",
        f"- Risk-controlled variants inspected: **{payload['trials']['v2_variants']}** "
        "(margin 0/0.5/1%, vol target 15/18/21%, no leverage).",
        f"- All switch variants inspected: **{payload['trials']['all_variants']}** "
        "(96 lookback/margin/confirmation switch variants plus the v2 grid).",
        f"- Reality-check observed max excess: **{rc['observed_max']*100:+.2f}% per 21d**.",
        f"- Reality-check p-value: **{rc['p_max']:.3f}** "
        f"(95th percentile {rc['p95_max']*100:+.2f}%).",
        f"- Risk-controlled excess over the method baseline: **{rc['observed_v2']*100:+.2f}% per 21d**, "
        f"one-sided bootstrap p **{rc['p_v2']:.3f}**.",
        f"- Deflated Sharpe: **{payload['dsr']['dsr']:.3f}** "
        f"(Sharpe {payload['dsr']['sharpe']:.3f}, expected max {payload['dsr']['sr0']:.3f}, "
        f"{payload['dsr']['trials']} trials).",
        "",
        "## Independent cohort replication: top-100 universe",
        "",
        "| Method | Final $10k | Total | CAGR | Sharpe | Avg maxDD | Worst-offset DD |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, row in cohort.items():
        lines.append(
            f"| {name} | ${row['final']:,.0f} | {row['total']*100:+.1f}% | "
            f"{row['cagr']*100:.1f}% | {row['sharpe']:.2f} | {row['maxdd']*100:+.1f}% | "
            f"{row['worst_maxdd']*100:+.1f}% |"
        )
    lines += [
        "",
        f"Cohort FF5+momentum alpha: **{payload['cohort_ff']['alpha_annual']*100:+.1f}%/yr** "
        f"(alpha t {payload['cohort_ff']['terms'][0]['t']:+.2f}, n={payload['cohort_ff']['n']}).",
        "",
        "## Read",
        "",
        payload["read"],
        "",
        "## Caveats",
        "",
        "- The reality check bootstraps overlapping 21-session rows; it is a max-statistic screen, not a clean forward test.",
        "- The top-100 cohort is a different universe, but the same time period; it is cohort replication, not time replication.",
        "- Deflated Sharpe and reality check answer different questions; both are reported.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    frame = pd.read_csv(INPUTS, parse_dates=["date"]).sort_values("date").reset_index(drop=True)
    v2 = _build(frame, 0.005, 0.18)
    final = frame[BASE].astype(float)

    variants = []
    labels = []
    for margin in (0.0, 0.005, 0.01):
        for target in (0.15, 0.18, 0.21):
            variants.append(_build(frame, margin, target))
            labels.append(("v2", margin, target))
    for lookback in range(1, 13):
        for margin in (0.0, 0.005, 0.01, 0.02):
            for confirm in (1, 2):
                variants.append(sv._switch(frame, lookback=lookback, margin=margin, confirm=confirm))
                labels.append(("switch", lookback, margin, confirm))
    matrix = np.column_stack([series.to_numpy(float) for series in variants])
    excess = matrix - final.to_numpy(float)[:, None]
    v2_index = labels.index(("v2", 0.005, 0.18))
    reality = _reality_check(excess, v2_index)

    trial_sharpes = []
    for series in variants:
        values = series.to_numpy(float)
        trial_sharpes.append(float(np.nanmean(values) / np.nanstd(values, ddof=1)))
    dsr = deflated_sharpe(v2.to_numpy(float), trial_sharpes)

    cohort_frame = _attach_final(pd.read_csv(COHORT, parse_dates=["date"]).sort_values("date").reset_index(drop=True))
    cohort_v2 = _build(cohort_frame, 0.005, 0.18)
    cohort_full = sv._switch(cohort_frame, margin=0.0)
    cohort_final = cohort_frame[BASE].astype(float)
    cohort = {
        "method baseline": _metrics(cohort_frame, cohort_final),
        "return-max switch": _metrics(cohort_frame, cohort_full),
        "risk-controlled switch": _metrics(cohort_frame, cohort_v2),
        "SPY same-grid": _metrics(cohort_frame, cohort_frame["spy_return"].astype(float)),
    }
    cohort_ff = rl._ff_attribution(cohort_frame, cohort_v2)

    read = (
        f"Formal multiple testing is mixed. Across {len(labels)} variants, the max "
        f"excess is {reality['observed_max']*100:+.2f}% per 21d with reality-check "
        f"p {reality['p_max']:.3f}. The risk-controlled switch's own excess over the method baseline is "
        f"{reality['observed_v2']*100:+.2f}% per 21d with one-sided p "
        f"{reality['p_v2']:.3f}; its deflated Sharpe is {dsr['dsr']:.3f}. "
        f"On the independent top-100 cohort, the risk-controlled switch is ${cohort['risk-controlled switch']['final']:,.0f} "
        f"vs ${cohort['method baseline']['final']:,.0f} for the method baseline and "
        f"${cohort['SPY same-grid']['final']:,.0f} for SPY same-grid; cohort FF5 alpha is "
        f"{cohort_ff['alpha_annual']*100:+.1f}%/yr (t {cohort_ff['terms'][0]['t']:+.2f}). "
        "The cohort result supports the mechanism but is weaker; the formal max-statistic "
        "screen does not certify the best-of-search claim."
    )
    payload = {
        "protocol": "v2-multiple-testing-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_end": str(frame["date"].max().date()),
        "v2": _metrics(frame, v2),
        "final": _metrics(frame, final),
        "trials": {"v2_variants": 9, "all_variants": len(labels)},
        "reality": reality,
        "dsr": dsr,
        "cohort": cohort,
        "cohort_ff": cohort_ff,
        "read": read,
    }
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2, default=float)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"wrote {REPORT_JSON}")
    print(f"wrote {REPORT_MD}")
    print(read)


if __name__ == "__main__":
    main()
