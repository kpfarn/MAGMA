"""Broader point-in-time evaluation and weight sensitivity for the three heads.

Unlike the original 100-name screen, this experiment uses a wider liquid
universe and the available long price history. It evaluates all seven non-empty
head subsets, several explicit blend policies, and a 10%-step simplex weight
grid. The grid is a sensitivity analysis, not a weight-selection procedure.

Run from the repository root with ``make heads-eval-expanded`` or from
``backend/`` with ``../venv/bin/python head_ablation_expanded.py``.
"""

import argparse
import json
import os
from datetime import datetime, timezone

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

try:  # flat imports when run from inside backend/
    from formulas import log_returns
    from head_ablation import (
        diffusion_scores,
        future_link_scores,
        percentile,
        resilience_scores,
        summarize,
    )
    from future_link import build_examples, monthly_snapshots
    from panel import load_market_data
except ImportError:  # package import: python -m backend.head_ablation_expanded
    from .formulas import log_returns
    from .head_ablation import (
        diffusion_scores,
        future_link_scores,
        percentile,
        resilience_scores,
        summarize,
    )
    from .future_link import build_examples, monthly_snapshots
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
RAW = os.path.join(ROOT, "data", "raw")
LOCAL = os.path.join(ROOT, ".local")
OUTPUT = os.path.join(ROOT, "data", "demo", "head_ablation_expanded")
HEADS = ("resilience", "future_link", "diffusion")
HEAD_LABELS = {"resilience": "Resilience", "future_link": "Future link", "diffusion": "Diffusion"}
COLORS = {"resilience": "#14b8a6", "future_link": "#3b82f6", "diffusion": "#f59e0b"}


def choose_universe(size: int, min_history: int) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Choose liquid, current index names with enough price history.

    Prices/membership are drawn from the cached panel. Selection uses trailing
    dollar volume only; point-in-time membership is applied when forming each
    evaluation cross-section. This remains a current-liquidity-selected cohort,
    and the report states that limitation explicitly.
    """
    panel = load_market_data()
    closes_all = panel["prices"]
    members_all = panel["members_all"]
    closes_all.index = pd.to_datetime(closes_all.index)
    members_all.index = pd.to_datetime(members_all.index)
    latest_members = members_all.iloc[-1].fillna(False).astype(bool)
    candidates = [
        ticker for ticker in closes_all.columns
        if ticker in latest_members.index
        and latest_members[ticker]
        and closes_all[ticker].notna().sum() >= min_history
        and closes_all[ticker].last_valid_index() is not None
        and closes_all[ticker].last_valid_index() >= closes_all.index[-1] - pd.Timedelta(days=10)
    ]

    dollar_volume = {}
    for ticker in candidates:
        path = os.path.join(RAW, f"{ticker}.csv")
        if not os.path.exists(path):
            continue
        try:
            raw = pd.read_csv(path, index_col=0, skiprows=[1, 2], parse_dates=True)
            tail = raw.tail(126)
            if {"Close", "Volume"}.issubset(tail.columns):
                value = (tail["Close"] * tail["Volume"]).replace([np.inf, -np.inf], np.nan).mean()
                if pd.notna(value):
                    dollar_volume[ticker] = float(value)
        except (OSError, ValueError, KeyError, pd.errors.ParserError):
            continue
    ranked = sorted(dollar_volume, key=dollar_volume.get, reverse=True)
    if len(ranked) < size:
        raise SystemExit(
            f"Only {len(ranked)} current constituents have >= {min_history} price rows; "
            f"cannot form requested {size}-name universe. Reduce --universe-size or --min-history."
        )
    names = ranked[:size]
    closes = closes_all[names].ffill(limit=3).dropna()
    members = members_all.reindex(index=closes.index, columns=names).fillna(False).astype(bool)
    return closes, members, names


def cross_section_percentile(values: np.ndarray, active: np.ndarray) -> np.ndarray:
    """Rank only current members; inactive names cannot affect ensemble ranks."""
    result = np.zeros(len(values), dtype=float)
    if active.sum():
        result[active] = percentile(values[active])
    return result


def model_specs() -> tuple[dict[str, dict[str, float]], list[dict]]:
    """Named subset comparisons plus a predeclared coarse weight simplex."""
    specs: dict[str, dict[str, float]] = {}
    groups = [
        ("resilience",), ("future_link",), ("diffusion",),
        ("resilience", "future_link"),
        ("resilience", "diffusion"),
        ("future_link", "diffusion"),
    ]
    for group in groups:
        key = "+".join(group)
        specs[key] = {head: 1 / len(group) for head in group}
    specs["method_map_50_30_20"] = {
        "resilience": 0.5, "future_link": 0.3, "diffusion": 0.2,
    }
    specs["equal_33_33_33"] = {head: 1 / 3 for head in HEADS}
    specs["return_pair_50_50"] = {"future_link": 0.5, "diffusion": 0.5}
    specs["risk_pair_50_50"] = {"resilience": 0.5, "diffusion": 0.5}

    grid = []
    for r in range(11):
        for f in range(11 - r):
            d = 10 - r - f
            weights = {"resilience": r / 10, "future_link": f / 10, "diffusion": d / 10}
            key = f"grid_r{r:02d}_f{f:02d}_d{d:02d}"
            specs[key] = weights
            grid.append({"key": key, **weights})
    return specs, grid


def forward_stats(returns: pd.DataFrame, names: list[str], position: int, horizon: int):
    window = returns.iloc[position + 1 : position + 1 + horizon]
    if len(window) < horizon:
        return None
    fwd = np.expm1(window.sum(axis=0)).reindex(names)
    vol = window.std(axis=0).reindex(names)
    cumulative = window.cumsum()
    drawdown = (cumulative - cumulative.cummax()).min(axis=0).reindex(names)
    return fwd, vol, drawdown


def evaluate(
    closes: pd.DataFrame,
    returns: pd.DataFrame,
    membership: pd.DataFrame,
    snapshots: list,
    examples: list,
    off_diagonal: np.ndarray,
    *,
    top_n: int,
    horizon: int,
    window: int,
    min_train: int,
    scenarios: int,
    max_lag: int,
    decay: float,
    alpha: float,
    top_k: int,
    l2: float,
) -> tuple[list, dict, np.ndarray, dict]:
    names = list(closes.columns)
    specs, grid = model_specs()
    records = []
    correlations = []
    for index in range(min_train, len(snapshots)):
        date = snapshots[index]["date"]
        position = returns.index.get_loc(date)
        targets = forward_stats(returns, names, position, horizon)
        if targets is None:
            continue
        fwd, vol, drawdown = targets
        active = membership.loc[date].reindex(names).fillna(False).to_numpy(dtype=bool).copy()
        active &= np.isfinite(fwd.to_numpy()) & np.isfinite(vol.to_numpy())
        active_indices = np.flatnonzero(active)
        if len(active_indices) < max(10, 2 * top_n):
            continue

        window_returns = returns.loc[:date].iloc[-window:].reindex(columns=names)
        adjacency = snapshots[index]["adjacency"]
        raw_scores = {
            "resilience": resilience_scores(adjacency, window_returns),
            "future_link": future_link_scores(snapshots, examples, off_diagonal, index, top_k, l2),
            "diffusion": diffusion_scores(adjacency, window_returns, scenarios, max_lag, decay, alpha),
        }
        scores = {key: cross_section_percentile(value, active) for key, value in raw_scores.items()}
        correlations.append(pd.DataFrame({key: scores[key][active] for key in HEADS}).corr(method="spearman").to_numpy())

        metric_by_model = {}
        for key, weights in specs.items():
            total = sum(weights.values())
            combined = sum(weight * scores[head] for head, weight in weights.items()) / total
            selected_scores = combined[active_indices]
            local_top = np.argsort(-selected_scores)[:top_n]
            local_bottom = np.argsort(selected_scores)[:top_n]
            fwd_values = fwd.to_numpy()[active_indices]
            vol_values = vol.to_numpy()[active_indices]
            dd_improvement = (-drawdown).to_numpy()[active_indices]
            top_mean = float(fwd_values[local_top].mean())
            bottom_mean = float(fwd_values[local_bottom].mean())
            metric_by_model[key] = {
                "ic": float(pd.Series(selected_scores).corr(pd.Series(fwd_values), method="spearman")),
                "vol_ic": float(pd.Series(selected_scores).corr(pd.Series(vol_values), method="spearman")),
                "drawdown_ic": float(pd.Series(selected_scores).corr(pd.Series(dd_improvement), method="spearman")),
                "long_short": top_mean - bottom_mean,
                "top_excess": top_mean - float(fwd_values.mean()),
                "downside_spread": float((fwd_values[local_bottom] < 0).mean() - (fwd_values[local_top] < 0).mean()),
            }
        records.append({
            "date": date.date().isoformat(),
            "n_members": int(active.sum()),
            "universe_return": float(fwd.to_numpy()[active_indices].mean()),
            "models": metric_by_model,
        })

    summary = {}
    for key in specs:
        summary[key] = {
            metric: summarize([record["models"][key][metric] for record in records])
            for metric in ("ic", "vol_ic", "drawdown_ic", "long_short", "top_excess", "downside_spread")
        }
        ls = summary[key]["long_short"]
        summary[key]["long_short_sharpe"] = (
            ls["mean"] / ls["std"] * np.sqrt(12) if ls["std"] and ls["std"] > 0 else 0.0
        )
    correlation = np.mean(correlations, axis=0) if correlations else np.zeros((3, 3))
    return records, summary, correlation, {"specs": specs, "grid": grid}


def make_charts(summary: dict, records: list, grid: list, chart_path: str, heatmap_path: str, top_n: int):
    plt.rcParams.update({
        "figure.facecolor": "#0b0f14", "axes.facecolor": "#121821",
        "axes.edgecolor": "#243040", "axes.labelcolor": "#e6edf3",
        "text.color": "#e6edf3", "xtick.color": "#8b9bb0", "ytick.color": "#8b9bb0",
        "grid.color": "#1e2937", "font.family": "DejaVu Sans",
    })
    displayed = [
        "resilience", "future_link", "diffusion", "resilience+future_link",
        "resilience+diffusion", "future_link+diffusion", "method_map_50_30_20",
        "equal_33_33_33", "return_pair_50_50",
    ]
    labels = [
        "Resilience", "Future link", "Diffusion", "R + F", "R + D", "F + D",
        "Method map", "Equal 3-way", "F + D 50/50",
    ]
    fig, axes = plt.subplots(2, 2, figsize=(16, 11))
    fig.suptitle("Expanded three-head ablation", fontsize=18, fontweight="bold", y=0.98)
    fig.text(0.5, 0.945, f"{len(records)} monthly folds · {top_n} names per tail · point-in-time membership cross-sections", ha="center", color="#8b9bb0", fontsize=10)

    ax = axes[0, 0]
    values = [summary[key]["ic"]["mean"] or 0 for key in displayed]
    errors = [(summary[key]["ic"]["std"] or 0) / np.sqrt(max(summary[key]["ic"]["n"], 1)) for key in displayed]
    bars = ax.barh(np.arange(len(displayed)), values, xerr=errors, color=[COLORS.get(key, "#c4b5fd") for key in displayed], alpha=.9)
    ax.set_yticks(np.arange(len(displayed)), labels); ax.invert_yaxis(); ax.axvline(0, color="#8b9bb0", lw=.8)
    ax.set_xlabel("Mean Spearman IC (forward return)"); ax.set_title("A · Return ranking", loc="left", fontweight="bold"); ax.grid(axis="x", alpha=.3)
    for bar, value in zip(bars, values):
        ax.text(value + (.001 if value >= 0 else -.001), bar.get_y() + bar.get_height()/2, f"{value:+.3f}", va="center", ha="left" if value >= 0 else "right", fontsize=8)

    ax = axes[0, 1]
    values = [summary[key]["long_short"]["mean"] * 100 for key in displayed]
    errors = [(summary[key]["long_short"]["std"] or 0) / np.sqrt(max(summary[key]["long_short"]["n"], 1)) * 100 for key in displayed]
    bars = ax.barh(np.arange(len(displayed)), values, xerr=errors, color=["#4ade80" if value >= 0 else "#f87171" for value in values], alpha=.9)
    ax.set_yticks(np.arange(len(displayed)), labels); ax.invert_yaxis(); ax.axvline(0, color="#8b9bb0", lw=.8)
    ax.set_xlabel("Mean top-minus-bottom forward return (%)"); ax.set_title("B · Long-short diagnostic", loc="left", fontweight="bold"); ax.grid(axis="x", alpha=.3)
    for bar, value, key in zip(bars, values, displayed):
        ax.text(value + (.04 if value >= 0 else -.04), bar.get_y()+bar.get_height()/2, f"{value:+.2f}% · SR {summary[key]['long_short_sharpe']:+.2f}", va="center", ha="left" if value >= 0 else "right", fontsize=7.5)

    ax = axes[1, 0]
    curve_keys = ["resilience", "future_link", "diffusion", "resilience+future_link", "future_link+diffusion", "method_map_50_30_20", "equal_33_33_33"]
    for key in curve_keys:
        values = np.array([record["models"][key]["long_short"] for record in records])
        ax.plot(pd.to_datetime([record["date"] for record in records]), np.cumprod(1 + values), label=key.replace("_", " ").replace("+", " + "), color=COLORS.get(key, "#c4b5fd"), lw=2 if key == "method_map_50_30_20" else 1.2)
    ax.axhline(1, color="#8b9bb0", ls="--", lw=.8); ax.set_ylabel("Growth of $1"); ax.set_title("C · Cumulative top-bottom return", loc="left", fontweight="bold"); ax.grid(alpha=.3); ax.legend(frameon=False, fontsize=7.5, ncol=2)
    ax.tick_params(axis="x", labelrotation=20)

    ax = axes[1, 1]
    risk_keys = ["resilience", "future_link", "diffusion", "resilience+future_link", "resilience+diffusion", "future_link+diffusion", "method_map_50_30_20", "equal_33_33_33"]
    risk_values = np.array([[summary[key][metric]["mean"] or 0 for metric in ("vol_ic", "drawdown_ic", "downside_spread")] for key in risk_keys])
    image = ax.imshow(risk_values, cmap="RdYlGn", aspect="auto", vmin=-.15, vmax=.15)
    ax.set_yticks(np.arange(len(risk_keys)), [key.replace("_", " ") for key in risk_keys], fontsize=8)
    ax.set_xticks([0, 1, 2], ["Volatility IC\n(negative helps risk)", "Drawdown IC\n(negative = smaller DD)", "Downside spread\n(positive helps)"])
    ax.set_title("D · Risk/downside contribution", loc="left", fontweight="bold")
    for i in range(len(risk_keys)):
        for j in range(3):
            value = risk_values[i, j]
            text = f"{value:+.3f}" if j < 2 else f"{value:+.1%}"
            ax.text(j, i, text, ha="center", va="center", fontsize=8, color="#111827")
    fig.colorbar(image, ax=ax, fraction=.045, pad=.03)
    fig.tight_layout(rect=(0, 0, 1, .925))
    os.makedirs(os.path.dirname(chart_path), exist_ok=True)
    fig.savefig(chart_path, dpi=180, facecolor=fig.get_facecolor()); plt.close(fig)

    # Rows are resilience weights; columns are future-link weights; diffusion
    # receives the remaining mass. This makes the method-map point explicit.
    matrix = np.full((11, 11), np.nan)
    for item in grid:
        r, f, d = round(item["resilience"] * 10), round(item["future_link"] * 10), round(item["diffusion"] * 10)
        matrix[r, f] = summary[item["key"]]["long_short_sharpe"]
    fig, ax = plt.subplots(figsize=(10, 8))
    im = ax.imshow(matrix, origin="lower", cmap="RdYlGn", aspect="equal")
    ticks = np.arange(0, 11, 2)
    ax.set_xticks(ticks, [f"{v/10:.1f}" for v in ticks]); ax.set_yticks(ticks, [f"{v/10:.1f}" for v in ticks])
    ax.set_xlabel("Future-link weight (diffusion = remainder)"); ax.set_ylabel("Resilience weight")
    ax.set_title("Weight sensitivity · annualized long-short Sharpe\n10%-step simplex; exploratory in-sample grid", fontweight="bold", pad=14)
    for (r, f), value in np.ndenumerate(matrix):
        if np.isfinite(value):
            ax.text(f, r, f"{value:+.1f}", ha="center", va="center", fontsize=7, color="#111827" if abs(value) > .55 else "#f8fafc")
    method_r, method_f = 5, 3
    ax.scatter([method_f], [method_r], marker="*", s=230, color="#111827", edgecolor="white", linewidth=1.2, label="Current 0.5/0.3/0.2")
    ax.legend(frameon=False, loc="upper right")
    fig.colorbar(im, ax=ax, label="Annualized Sharpe"); fig.tight_layout()
    fig.savefig(heatmap_path, dpi=180, facecolor=fig.get_facecolor()); plt.close(fig)


def markdown_report(payload: dict) -> str:
    summary, grid = payload["summary"], payload["weight_grid"]
    named = ["resilience", "future_link", "diffusion", "resilience+future_link", "resilience+diffusion", "future_link+diffusion", "method_map_50_30_20", "equal_33_33_33", "return_pair_50_50", "risk_pair_50_50"]
    labels = {
        "resilience": "Resilience", "future_link": "Future link", "diffusion": "Diffusion",
        "resilience+future_link": "Resilience + future link", "resilience+diffusion": "Resilience + diffusion",
        "future_link+diffusion": "Future link + diffusion", "method_map_50_30_20": "Method map (0.5/0.3/0.2)",
        "equal_33_33_33": "All three, equal", "return_pair_50_50": "Future link + diffusion (50/50)",
        "risk_pair_50_50": "Resilience + diffusion (50/50)",
    }
    lines = [
        f"# Expanded three-head ablation — {payload['as_of']}", "",
        f"**{payload['universe']} stocks**; {payload['folds']} monthly out-of-sample folds, {payload['start']} → {payload['end']}; "
        f"trailing graph window {payload['window']} trading days, {payload['horizon']}-day forward return target.", "",
        f"Universe selection: {payload['selection']}. Evaluation cross-sections apply cached point-in-time S&P 500 membership; "
        f"the eligible cross-section ranged from {payload['members_min']} to {payload['members_max']} names. "
        "Scores are percentiles within each date's eligible cross-section. The graph uses the fixed selected cohort.", "",
        "## Head combinations", "",
        "| Model | Mean IC (t) | Top−bottom return (t) | LS Sharpe | Top excess | Vol IC | Drawdown IC | Downside spread |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key in named:
        item = summary[key]
        lines.append(
            f"| {labels[key]} | {item['ic']['mean']:+.3f} ({item['ic']['t']:+.2f}) | "
            f"{item['long_short']['mean']:+.2%} ({item['long_short']['t']:+.2f}) | "
            f"{item['long_short_sharpe']:+.2f} | {item['top_excess']['mean']:+.2%} | "
            f"{item['vol_ic']['mean']:+.3f} | {item['drawdown_ic']['mean']:+.3f} | "
            f"{item['downside_spread']['mean']:+.2%} |"
        )
    grid_rows = sorted(grid, key=lambda item: summary[item["key"]]["long_short_sharpe"], reverse=True)
    lines.extend([
        "", "## Weight sensitivity", "",
        "The 66-point simplex grid uses 10%-step weights over resilience, future link, and diffusion. "
        "This is a descriptive sensitivity scan on the full evaluation sample—not a valid way to select a final recommendation. "
        "A weight picked from this table needs a separate untouched holdout or nested walk-forward test.", "",
        "| Weights (R/F/D) | Mean IC | Top−bottom return | LS Sharpe |",
        "|---|---:|---:|---:|",
    ])
    for item in grid_rows[:8]:
        key = item["key"]
        lines.append(
            f"| {item['resilience']:.1f}/{item['future_link']:.1f}/{item['diffusion']:.1f} | "
            f"{summary[key]['ic']['mean']:+.3f} | {summary[key]['long_short']['mean']:+.2%} | "
            f"{summary[key]['long_short_sharpe']:+.2f} |"
        )
    lines.extend([
        "", "![Head combination metrics](../../.local/heads_ablation_expanded.png)", "",
        "![Weight sensitivity heatmap](../../.local/heads_ablation_weights.png)", "",
        "## Interpretation and limitations", "",
        "- The report includes all three single heads, all three two-head combinations, and three-head blends; "
        "the 0.5/0.3/0.2 method-map blend is shown as a comparator, not assumed optimal.",
        "- Monthly folds are non-overlapping at the default 21-day rebalance/horizon. Reported t-statistics are simple fold-level "
        "statistics and do not correct for cross-sectional dependence, the weight grid, or other research choices.",
        "- Point-in-time membership restricts evaluation, but the fixed cohort is selected from current constituents by recent liquidity. "
        "That survivor/current-liquidity selection can bias results; exits without a priceable forward return are not charged as total losses.",
        "- Long-short results are gross diagnostics without turnover costs, borrow costs, or a portfolio implementation. "
        "The three scores are research proxies, not a validated buy list.",
        "- For investable long-only return paths, costed net returns, and one-sided significance tests across cohort "
        "sizes, see `data/demo/head_pit_eval.md` (`make heads-eval-pit`).",
        "", f"Generated outputs: `{payload['json_path']}`, `{payload['markdown_path']}`, "
        "`.local/heads_ablation_expanded.png`, `.local/heads_ablation_weights.png`, and `.local/heads_ablation_expanded.csv`.", "",
    ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe-size", type=int, default=150)
    parser.add_argument("--min-history", type=int, default=2200, help="minimum available daily prices per selected name")
    parser.add_argument("--window", type=int, default=126)
    parser.add_argument("--max-lag", type=int, default=3)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--margin", type=float, default=0.05)
    parser.add_argument("--min-t", type=float, default=2.5)
    parser.add_argument("--every", type=int, default=21)
    parser.add_argument("--horizon", type=int, default=21)
    parser.add_argument("--min-train", type=int, default=12)
    parser.add_argument("--scenarios", type=int, default=20)
    parser.add_argument("--decay", type=float, default=0.5)
    parser.add_argument("--alpha", type=float, default=0.65)
    parser.add_argument("--l2", type=float, default=1.0)
    parser.add_argument("--top", type=int, default=20)
    args = parser.parse_args()

    closes, membership, names = choose_universe(args.universe_size, args.min_history)
    returns = pd.DataFrame({ticker: log_returns(closes[ticker]) for ticker in names}).replace([np.inf, -np.inf], np.nan).dropna()
    membership = membership.reindex(returns.index)
    snapshots = monthly_snapshots(returns, window=args.window, max_lag=args.max_lag, top_k=args.top_k, margin=args.margin, min_t=args.min_t, every=args.every)
    examples, off_diagonal = build_examples(snapshots)
    min_train = min(max(args.min_train, 6), len(examples) - 1)
    records, summary, correlation, models = evaluate(
        closes, returns, membership, snapshots, examples, off_diagonal,
        top_n=args.top, horizon=args.horizon, window=args.window, min_train=min_train,
        scenarios=args.scenarios, max_lag=args.max_lag, decay=args.decay, alpha=args.alpha,
        top_k=args.top_k, l2=args.l2,
    )
    if not records:
        raise SystemExit("No evaluation folds with enough point-in-time members and forward returns")

    start, end = records[0]["date"], records[-1]["date"]
    as_of = snapshots[-1]["date"].date().isoformat()
    selection = f"top {len(names)} current S&P 500 constituents by trailing 126-day dollar volume with >= {args.min_history} daily prices"
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of": as_of, "universe": len(names), "tickers": names,
        "folds": len(records), "start": start, "end": end,
        "window": args.window, "every": args.every, "horizon": args.horizon,
        "min_train": min_train, "top_n": args.top, "min_history": args.min_history,
        "selection": selection, "summary": summary, "records": records,
        "members_min": min(record["n_members"] for record in records),
        "members_max": max(record["n_members"] for record in records),
        "specs": models["specs"], "weight_grid": models["grid"],
        "correlation": {"labels": list(HEADS), "matrix": correlation.tolist()},
        "caveat": "Current-liquidity-selected fixed cohort; point-in-time membership is applied to evaluation only. No delisting loss overlay or costs. Weight grid is exploratory and in-sample.",
    }
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    os.makedirs(LOCAL, exist_ok=True)
    json_path = OUTPUT + ".json"
    markdown_path = OUTPUT + ".md"
    chart_path = os.path.join(LOCAL, "heads_ablation_expanded.png")
    heatmap_path = os.path.join(LOCAL, "heads_ablation_weights.png")
    payload["json_path"], payload["markdown_path"] = "data/demo/head_ablation_expanded.json", "data/demo/head_ablation_expanded.md"
    with open(json_path, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(markdown_path, "w") as handle:
        handle.write(markdown_report(payload))
    rows = []
    for key, weights in models["specs"].items():
        item = summary[key]
        rows.append({"model": key, **weights, "ic_mean": item["ic"]["mean"], "ic_t": item["ic"]["t"], "long_short_mean": item["long_short"]["mean"], "long_short_t": item["long_short"]["t"], "long_short_sharpe": item["long_short_sharpe"], "top_excess_mean": item["top_excess"]["mean"], "vol_ic_mean": item["vol_ic"]["mean"], "drawdown_ic_mean": item["drawdown_ic"]["mean"], "downside_spread_mean": item["downside_spread"]["mean"]})
    pd.DataFrame(rows).to_csv(os.path.join(LOCAL, "heads_ablation_expanded.csv"), index=False)
    make_charts(summary, records, models["grid"], chart_path, heatmap_path, args.top)

    print(f"Expanded head ablation: {len(names)} selected stocks; {len(records)} monthly folds; {start} → {end}; {args.horizon}-day target")
    print("Model                         IC (t)       top-bottom     LS Sharpe     vol IC")
    for key in ("resilience", "future_link", "diffusion", "resilience+future_link", "resilience+diffusion", "future_link+diffusion", "method_map_50_30_20", "equal_33_33_33"):
        item = summary[key]
        print(f"{key:<29} {item['ic']['mean']:+.3f} ({item['ic']['t']:+.2f})  {item['long_short']['mean']:+.2%}       {item['long_short_sharpe']:+.2f}        {item['vol_ic']['mean']:+.3f}")
    best_grid = max(models["grid"], key=lambda item: summary[item["key"]]["long_short_sharpe"])
    print(f"Highest in-sample grid Sharpe: {best_grid['resilience']:.1f}/{best_grid['future_link']:.1f}/{best_grid['diffusion']:.1f} = {summary[best_grid['key']]['long_short_sharpe']:+.2f} (exploratory; not a recommendation)")
    print(f"Wrote {json_path}\nWrote {markdown_path}\nWrote {chart_path}\nWrote {heatmap_path}\nWrote {os.path.join(LOCAL, 'heads_ablation_expanded.csv')}")


if __name__ == "__main__":
    main()
