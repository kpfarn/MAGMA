"""Long-short and neutral-construction diagnostics for future-link v2.

Reads the cached per-fold scores (no model refit) and evaluates:

* plain dollar-neutral top/bottom 20,
* market-beta-neutral top/bottom 20,
* sector-demeaned top/bottom 20 where sector coverage is available.

Costs are charged on both legs. Borrow/locate costs are still omitted.
"""

from __future__ import annotations

import json
import os
import pickle

import numpy as np
import pandas as pd

try:
    from formulas import log_returns
    from head_pit_eval import block_summary, return_summary
    from panel import load_market_data
except ImportError:
    from .formulas import log_returns
    from .head_pit_eval import block_summary, return_summary
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
CACHE = os.path.join(DEMO, "future_link_v2_cache.pkl")
SECTORS = os.path.join(DEMO, "sectors100.json")
OUT = os.path.join(DEMO, "v2_long_short.md")
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
)
TOP = 20
COST_BPS = 10.0


def load_rows() -> list[dict]:
    with open(CACHE, "rb") as handle:
        return pickle.load(handle)


def market_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    market = load_market_data(include_outcomes=True)
    prices = market["prices"].sort_index()
    prices.index = pd.to_datetime(prices.index)
    logret = pd.DataFrame(
        {name: log_returns(prices[name]) for name in prices.columns}, index=prices.index
    )
    return logret, market["total_loss_returns"].reindex(index=prices.index)


def betas(logret: pd.DataFrame, date: str, names: list[str], window: int = 126) -> np.ndarray:
    stamp = pd.Timestamp(date)
    position = logret.index.get_loc(stamp)
    history = logret.iloc[position - window + 1 : position + 1].reindex(columns=names)
    market = history.mean(axis=1)
    variance = float(market.var())
    if variance <= 0:
        return np.ones(len(names))
    covariance = history.apply(lambda series: series.cov(market))
    return (covariance / variance).fillna(1.0).to_numpy(dtype=float)


def portfolio_return(row: dict, signal: np.ndarray, beta: np.ndarray, sectors: dict,
                     previous: dict, mode: str) -> tuple[float, float]:
    names, forward = row["names"], row["forward"]
    order = np.argsort(-signal, kind="stable")
    long_idx, short_idx = order[:TOP], order[-TOP:]
    gross = float(forward[long_idx].mean() - forward[short_idx].mean())
    if mode == "beta":
        portfolio_beta = float(beta[long_idx].mean() - beta[short_idx].mean())
        gross -= portfolio_beta * float(forward.mean())
    turnover = (
        len(set(np.array(names)[long_idx]) - previous["long"])
        + len(set(np.array(names)[short_idx]) - previous["short"])
    ) / (2 * TOP)
    previous["long"] = set(np.array(names)[long_idx])
    previous["short"] = set(np.array(names)[short_idx])
    return gross, gross - turnover * COST_BPS / 10000.0


def sector_neutral(signal: np.ndarray, names: list[str], sectors: dict) -> np.ndarray:
    groups: dict[str, list[int]] = {}
    for index, name in enumerate(names):
        groups.setdefault(sectors.get(name, "__unknown__"), []).append(index)
    output = signal.copy()
    for indices in groups.values():
        if len(indices) < 3:
            continue
        values = signal[indices]
        output[indices] = values - values.mean()
    return output


def run_model(rows: list[dict], key: str, logret: pd.DataFrame, sectors: dict) -> dict:
    results = {}
    for split, start, end in SPLITS:
        subset = [
            row for row in rows
            if start <= row["date"] <= end and key in row["scores"]
        ]
        if len(subset) < 3:
            continue
        for mode in ("dollar", "beta", "sector"):
            previous = {"long": set(), "short": set()}
            gross, net = [], []
            for row in subset:
                signal = np.asarray(row["scores"][key], dtype=float)
                if mode == "sector":
                    signal = sector_neutral(signal, row["names"], sectors)
                market_beta = betas(logret, row["date"], row["names"])
                g, n = portfolio_return(row, signal, market_beta, sectors, previous, mode)
                gross.append(g)
                net.append(n)
            path = return_summary(net, seed=900 + len(split))
            test = block_summary(gross, seed=901 + len(split), block=6)
            test_net = block_summary(net, seed=902 + len(split), block=6)
            results[f"{split}:{mode}"] = {
                "folds": len(subset),
                "gross_mean": test["mean"], "gross_t": test["t"], "gross_p": test["p_one_sided"],
                "net_mean": test_net["mean"], "net_t": test_net["t"], "net_p": test_net["p_one_sided"],
                "net_sharpe": path["sharpe"], "net_cagr": path["cagr"],
                "net_max_drawdown": path["max_drawdown"],
            }
    return results


def main() -> None:
    rows = load_rows()
    logret, _ = market_data()
    sectors = json.load(open(SECTORS)) if os.path.exists(SECTORS) else {}
    keys = sorted({
        key for row in rows for key in row["scores"]
        if key.startswith("fl_v2_") or key == "momentum_126_skip21"
    })
    lines = [
        "# Future-link v2 long-short and neutral constructions",
        "",
        f"{len(rows)} folds, top/bottom {TOP}, {COST_BPS:.0f} bps per leg. "
        "Borrow/locate costs are omitted.",
        "",
        "| Model | Split | Construction | Gross/mo | t | p | Net/mo | Net Sharpe | Net DD |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for key in keys:
        result = run_model(rows, key, logret, sectors)
        for name, item in result.items():
            split, mode = name.split(":")
            lines.append(
                f"| {key} | {split} | {mode} | {item['gross_mean']*100:+.2f}% | "
                f"{item['gross_t']:+.2f} | {item['gross_p']:.3f} | {item['net_mean']*100:+.2f}% | "
                f"{item['net_sharpe']:+.2f} | {item['net_max_drawdown']*100:+.1f}% |"
            )
        print(f"{key}: " + ", ".join(
            f"{name} net {item['net_mean']*100:+.2f}%/mo" for name, item in result.items()
            if name.endswith(":beta") or name.endswith(":dollar")
        ), flush=True)
    with open(OUT, "w") as handle:
        handle.write("\n".join(lines) + "\n")
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
