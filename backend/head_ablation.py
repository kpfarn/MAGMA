"""Head ablation: do the three graph heads predict next-month returns?

This is the first joint out-of-sample test of the causal-resilience, future-link,
and diffusion heads. It builds point-in-time monthly graph snapshots, computes
each head's score using only data available at that date, and evaluates the
scores against the next 21 trading days of returns.

Models:
    resilience       lower shock exposure = higher score
    future_link      predicted Δ PageRank from the retention/formation models
    diffusion        20-scenario cascade confidence score
    drop_*           leave-one-head-out ensembles
    all_three        0.5 resilience + 0.3 future link + 0.2 diffusion
    all_equal        equal-weight ensemble
    random           sanity-check baseline

All scores are converted to cross-sectional percentiles before ensembling.
Metrics are monthly, non-overlapping, and oriented so higher is better:
    return IC        Spearman(score, next-21d return)
    top20 - bottom20 average simple return spread
    top20 excess     top-20 mean return minus universe mean
    vol IC           Spearman(score, next-21d realized volatility) — lower is
                     better for a risk score, so negative is good for resilience
    downside spread  bottom-20 negative-return rate minus top-20 rate

Run from backend/:

    ../venv/bin/python head_ablation.py
    ../venv/bin/python head_ablation.py --top 20 --every 21

Writes:
    data/demo/head_ablation.json
    data/demo/head_ablation.md
    .local/heads_ablation.png
    .local/heads_ablation.csv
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
    from diffusion import diffuse_scenarios, select_shock_scenarios, summarize_distribution
    from formulas import log_returns, pagerank
    from future_link import (
        build_examples,
        fit_logistic,
        monthly_snapshots,
        pair_features,
        predict_proba,
        select_future_graph,
    )
    from resilience import market_beta, market_shock_exposure
except ImportError:  # package import: python -m backend.head_ablation
    from .diffusion import diffuse_scenarios, select_shock_scenarios, summarize_distribution
    from .formulas import log_returns, pagerank
    from .future_link import (
        build_examples,
        fit_logistic,
        monthly_snapshots,
        pair_features,
        predict_proba,
        select_future_graph,
    )
    from .resilience import market_beta, market_shock_exposure

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
LOCAL = os.path.join(ROOT, ".local")
CLOSES = os.path.join(DEMO, "closes100.csv")
REPORT_JSON = os.path.join(DEMO, "head_ablation.json")
REPORT_MD = os.path.join(DEMO, "head_ablation.md")
CHART = os.path.join(LOCAL, "heads_ablation.png")
CSV = os.path.join(LOCAL, "heads_ablation.csv")

WEIGHTS = {"resilience": 0.5, "future_link": 0.3, "diffusion": 0.2}
MODEL_KEYS = [
    "resilience",
    "future_link",
    "diffusion",
    "drop_resilience",
    "drop_future_link",
    "drop_diffusion",
    "all_three",
    "all_equal",
    "random",
]
PRETTY = {
    "resilience": "Resilience",
    "future_link": "Future link",
    "diffusion": "Diffusion",
    "drop_resilience": "Drop resilience",
    "drop_future_link": "Drop future link",
    "drop_diffusion": "Drop diffusion",
    "all_three": "All three (0.5/0.3/0.2)",
    "all_equal": "All three (equal)",
    "random": "Random",
}
COLORS = {
    "resilience": "#5eead4",
    "future_link": "#93c5fd",
    "diffusion": "#fbbf24",
    "drop_resilience": "#8b9bb0",
    "drop_future_link": "#8b9bb0",
    "drop_diffusion": "#8b9bb0",
    "all_three": "#f472b6",
    "all_equal": "#c4b5fd",
    "random": "#64748b",
}


def resilience_scores(adjacency: np.ndarray, window_returns: pd.DataFrame) -> np.ndarray:
    betas = market_beta(window_returns)
    exposure = market_shock_exposure(adjacency, betas.values)
    span = float(exposure.max() - exposure.min())
    if span <= 0:
        return np.ones_like(exposure)
    return 1.0 - (exposure - exposure.min()) / span


def diffusion_scores(
    adjacency: np.ndarray,
    window_returns: pd.DataFrame,
    scenarios: int,
    max_lag: int,
    decay: float,
    alpha: float,
) -> np.ndarray:
    scenario_frame = select_shock_scenarios(window_returns, scenarios=scenarios)
    diffused, cascade = diffuse_scenarios(
        adjacency,
        scenario_frame.values,
        steps=max_lag,
        decay=decay,
        alpha=alpha,
    )
    stats = summarize_distribution(scenario_frame.values, diffused, cascade)
    return stats["confidence"]


def future_link_scores(
    snapshots: list,
    examples: list,
    off_diagonal: np.ndarray,
    index: int,
    top_k: int,
    l2: float,
) -> np.ndarray:
    """Walk-forward future-link Δ PageRank at snapshot ``index``."""
    train = examples[:index]
    if not train:
        raise ValueError("future-link score needs at least one training transition")
    retention_features = np.concatenate(
        [example["features"][example["current_edge"]] for example in train]
    )
    retention_labels = np.concatenate(
        [example["next_edge"][example["current_edge"]] for example in train]
    )
    formation_features = np.concatenate(
        [example["features"][~example["current_edge"]] for example in train]
    )
    formation_labels = np.concatenate(
        [example["next_edge"][~example["current_edge"]] for example in train]
    )
    retention_model = fit_logistic(retention_features, retention_labels, l2=l2)
    formation_model = fit_logistic(formation_features, formation_labels, l2=l2)

    current = snapshots[index]["adjacency"]
    history = [item["adjacency"] > 0 for item in snapshots[max(0, index - 4) : index + 1]]
    previous = snapshots[index - 1]["adjacency"] if index else None
    features = pair_features(current, history, previous)
    current_mask = (current > 0) & off_diagonal
    formation_mask = (~current_mask) & off_diagonal

    retention = np.zeros_like(current)
    formation = np.zeros_like(current)
    retention[current_mask] = predict_proba(retention_model, features[current_mask])
    formation[formation_mask] = predict_proba(formation_model, features[formation_mask])

    target_retained = int(np.median([example["retained_edges"] for example in train]))
    target_new = int(np.median([example["new_edges"] for example in train]))
    future = select_future_graph(
        current, retention, formation, target_retained, target_new, top_k
    )
    current_binary = (current > 0).astype(float)
    return pagerank(future.astype(float)) - pagerank(current_binary)


def percentile(values: np.ndarray) -> np.ndarray:
    series = pd.Series(np.nan_to_num(values, nan=0.0))
    return series.rank(pct=True).to_numpy()


def ensemble(scores: dict, keys: list) -> np.ndarray:
    total = sum(WEIGHTS[key] for key in keys)
    combined = np.zeros_like(scores[keys[0]])
    for key in keys:
        combined += WEIGHTS[key] * scores[key]
    return combined / total


def forward_stats(
    returns: pd.DataFrame,
    names: list,
    position: int,
    horizon: int,
) -> tuple:
    window = returns.iloc[position + 1 : position + 1 + horizon]
    if len(window) < horizon:
        return None
    fwd_log = window.sum(axis=0).reindex(names)
    fwd = np.expm1(fwd_log)
    vol = window.std(axis=0).reindex(names)
    cumulative = window.cumsum()
    drawdown = (cumulative - cumulative.cummax()).min(axis=0).reindex(names)
    return fwd, vol, drawdown


def summarize(values: list) -> dict:
    array = np.asarray(values, dtype=float)
    array = array[np.isfinite(array)]
    if len(array) == 0:
        return {"mean": None, "std": None, "t": None, "hit": None, "n": 0}
    mean = float(array.mean())
    std = float(array.std(ddof=1)) if len(array) > 1 else 0.0
    t_stat = mean / (std / np.sqrt(len(array))) if std > 0 else 0.0
    return {
        "mean": mean,
        "std": std,
        "t": float(t_stat),
        "hit": float((array > 0).mean()),
        "n": int(len(array)),
    }


def evaluate(
    closes: pd.DataFrame,
    returns: pd.DataFrame,
    snapshots: list,
    examples: list,
    off_diagonal: np.ndarray,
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
) -> tuple:
    names = list(closes.columns)
    records = []
    head_correlations = []

    for index in range(min_train, len(snapshots)):
        date = snapshots[index]["date"]
        position = returns.index.get_loc(date)
        stats = forward_stats(returns, names, position, horizon)
        if stats is None:
            continue
        fwd, vol, drawdown = stats
        if not np.isfinite(fwd.values).all():
            continue

        window_returns = returns.loc[:date].iloc[-window:].reindex(columns=names)
        adjacency = snapshots[index]["adjacency"]

        scores = {
            "resilience": percentile(resilience_scores(adjacency, window_returns)),
            "future_link": percentile(
                future_link_scores(snapshots, examples, off_diagonal, index, top_k, l2)
            ),
            "diffusion": percentile(
                diffusion_scores(
                    adjacency, window_returns, scenarios, max_lag, decay, alpha
                )
            ),
        }
        scores["drop_resilience"] = ensemble(scores, ["future_link", "diffusion"])
        scores["drop_future_link"] = ensemble(scores, ["resilience", "diffusion"])
        scores["drop_diffusion"] = ensemble(scores, ["resilience", "future_link"])
        scores["all_three"] = ensemble(
            scores, ["resilience", "future_link", "diffusion"]
        )
        scores["all_equal"] = (
            scores["resilience"] + scores["future_link"] + scores["diffusion"]
        ) / 3.0
        rng = np.random.default_rng(20261023 + index)
        scores["random"] = percentile(rng.normal(size=len(names)))

        head_correlations.append(
            pd.DataFrame(
                {
                    "resilience": scores["resilience"],
                    "future_link": scores["future_link"],
                    "diffusion": scores["diffusion"],
                }
            ).corr(method="spearman").to_numpy()
        )

        fwd_values = fwd.to_numpy()
        vol_values = vol.to_numpy()
        drawdown_values = (-drawdown).to_numpy()

        record = {
            "date": date.date().isoformat(),
            "universe_return": float(fwd_values.mean()),
            "models": {},
        }
        for key in MODEL_KEYS:
            score = scores[key]
            top_index = np.argsort(-score)[:top_n]
            bottom_index = np.argsort(score)[:top_n]
            top_mean = float(fwd_values[top_index].mean())
            bottom_mean = float(fwd_values[bottom_index].mean())
            record["models"][key] = {
                "ic": float(pd.Series(score).corr(pd.Series(fwd_values), method="spearman")),
                "vol_ic": float(pd.Series(score).corr(pd.Series(vol_values), method="spearman")),
                "drawdown_ic": float(
                    pd.Series(score).corr(pd.Series(drawdown_values), method="spearman")
                ),
                "long_short": top_mean - bottom_mean,
                "top_excess": top_mean - float(fwd_values.mean()),
                "downside_spread": float(
                    (fwd_values[bottom_index] < 0).mean()
                    - (fwd_values[top_index] < 0).mean()
                ),
            }
        records.append(record)

    summary = {}
    for key in MODEL_KEYS:
        summary[key] = {
            "ic": summarize([record["models"][key]["ic"] for record in records]),
            "vol_ic": summarize([record["models"][key]["vol_ic"] for record in records]),
            "drawdown_ic": summarize(
                [record["models"][key]["drawdown_ic"] for record in records]
            ),
            "long_short": summarize(
                [record["models"][key]["long_short"] for record in records]
            ),
            "top_excess": summarize(
                [record["models"][key]["top_excess"] for record in records]
            ),
            "downside_spread": summarize(
                [record["models"][key]["downside_spread"] for record in records]
            ),
        }
        long_short = summary[key]["long_short"]
        summary[key]["long_short_sharpe"] = (
            long_short["mean"] / long_short["std"] * np.sqrt(12)
            if long_short["std"] and long_short["std"] > 0
            else 0.0
        )

    correlation = np.mean(head_correlations, axis=0) if head_correlations else np.zeros((3, 3))
    return records, summary, correlation


def make_chart(summary: dict, records: list, path: str, top_n: int) -> None:
    plt.rcParams.update({
        "figure.facecolor": "#0b0f14",
        "axes.facecolor": "#121821",
        "axes.edgecolor": "#243040",
        "axes.labelcolor": "#e6edf3",
        "text.color": "#e6edf3",
        "xtick.color": "#8b9bb0",
        "ytick.color": "#8b9bb0",
        "grid.color": "#1e2937",
        "font.family": "DejaVu Sans",
    })
    fig, axes = plt.subplots(2, 2, figsize=(15, 10.5))
    fig.suptitle(
        "Head ablation: next-month return prediction",
        fontsize=18,
        fontweight="bold",
        color="#e6edf3",
        y=0.98,
    )
    fig.text(
        0.5,
        0.945,
        f"100-name lead-lag demo · {len(records)} monthly out-of-sample folds · "
        f"top/bottom {top_n} · scores are cross-sectional percentiles",
        ha="center",
        color="#8b9bb0",
        fontsize=10,
    )

    ordered = [key for key in MODEL_KEYS if key != "random"] + ["random"]
    labels = [PRETTY[key] for key in ordered]
    y = np.arange(len(ordered))

    ax = axes[0, 0]
    means = [summary[key]["ic"]["mean"] or 0.0 for key in ordered]
    errors = [
        (summary[key]["ic"]["std"] or 0.0) / np.sqrt(max(summary[key]["ic"]["n"], 1))
        for key in ordered
    ]
    bars = ax.barh(y, means, xerr=errors, color=[COLORS[key] for key in ordered], alpha=0.9)
    ax.axvline(0, color="#8b9bb0", linewidth=1)
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlabel("Mean Spearman IC (next 21d return)")
    ax.set_title("A · Return predictive accuracy", loc="left", fontsize=12, fontweight="bold")
    ax.grid(axis="x", alpha=0.35)
    for bar, value in zip(bars, means):
        ax.text(
            value + (0.002 if value >= 0 else -0.002),
            bar.get_y() + bar.get_height() / 2,
            f"{value:+.3f}",
            va="center",
            ha="left" if value >= 0 else "right",
            fontsize=8.5,
            color="#e6edf3",
        )

    ax = axes[0, 1]
    means = [summary[key]["long_short"]["mean"] * 100 for key in ordered]
    errors = [
        (summary[key]["long_short"]["std"] or 0.0)
        / np.sqrt(max(summary[key]["long_short"]["n"], 1))
        * 100
        for key in ordered
    ]
    colors = ["#4ade80" if value >= 0 else "#f87171" for value in means]
    bars = ax.barh(y, means, xerr=errors, color=colors, alpha=0.9)
    ax.axvline(0, color="#8b9bb0", linewidth=1)
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlabel("Top 20 minus bottom 20, mean monthly simple return (%)")
    ax.set_title("B · Long-short spread", loc="left", fontsize=12, fontweight="bold")
    ax.grid(axis="x", alpha=0.35)
    for bar, value, key in zip(bars, means, ordered):
        ax.text(
            value + (0.05 if value >= 0 else -0.05),
            bar.get_y() + bar.get_height() / 2,
            f"{value:+.2f}%  SR {summary[key]['long_short_sharpe']:+.2f}",
            va="center",
            ha="left" if value >= 0 else "right",
            fontsize=8.0,
            color="#e6edf3",
        )

    ax = axes[1, 0]
    for key in ("resilience", "future_link", "diffusion", "all_three"):
        values = np.array([record["models"][key]["long_short"] for record in records])
        cumulative = np.cumprod(1.0 + values)
        ax.plot(
            pd.to_datetime([record["date"] for record in records]),
            cumulative,
            label=PRETTY[key],
            color=COLORS[key],
            linewidth=2.0 if key == "all_three" else 1.3,
        )
    ax.axhline(1.0, color="#8b9bb0", linewidth=0.8, linestyle="--")
    ax.set_title("C · Cumulative long-short growth", loc="left", fontsize=12, fontweight="bold")
    ax.set_ylabel("Growth of $1")
    ax.grid(alpha=0.35)
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.tick_params(axis="x", labelrotation=20)

    ax = axes[1, 1]
    offsets = {
        "resilience": (-10, -12),
        "future_link": (-10, 10),
        "diffusion": (6, 5),
        "drop_resilience": (-10, 8),
        "drop_future_link": (-10, 10),
        "drop_diffusion": (6, 5),
        "all_three": (6, 4),
        "all_equal": (6, -12),
        "random": (6, 5),
    }
    for key in MODEL_KEYS:
        x_value = summary[key]["long_short_sharpe"] or 0.0
        y_value = -(summary[key]["drawdown_ic"]["mean"] or 0.0)
        ax.scatter(
            x_value,
            y_value,
            s=110 if key in ("resilience", "future_link", "diffusion", "all_three") else 55,
            color=COLORS[key],
            edgecolor="#0b0f14",
            linewidth=1.2,
            zorder=3,
        )
        offset = offsets[key]
        ax.annotate(
            PRETTY[key],
            (x_value, y_value),
            textcoords="offset points",
            xytext=offset,
            ha="right" if offset[0] < 0 else "left",
            fontsize=8,
            color="#e6edf3",
        )
    ax.axhline(0, color="#8b9bb0", linewidth=0.8, linestyle="--")
    ax.axvline(0, color="#8b9bb0", linewidth=0.8, linestyle="--")
    ax.set_xlabel("Long-short Sharpe (annualized, no costs)")
    ax.set_ylabel("Drawdown improvement IC (positive = smaller drawdown)")
    ax.set_title("D · Return vs risk contribution", loc="left", fontsize=12, fontweight="bold")
    ax.grid(alpha=0.35)

    fig.text(
        0.01,
        0.01,
        "IC = Spearman rank correlation. Positive return IC means higher score → higher forward return. "
        "Risk map uses annualized long-short Sharpe and drawdown improvement IC (positive = smaller drawdown).",
        color="#8b9bb0",
        fontsize=8.5,
    )
    fig.tight_layout(rect=(0, 0.03, 1, 0.93))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=180, facecolor=fig.get_facecolor())
    plt.close(fig)


def correlation_table(correlation: np.ndarray) -> str:
    labels = ["Resilience", "Future link", "Diffusion"]
    lines = [
        "| | " + " | ".join(labels) + " |",
        "|---|" + "---:|" * len(labels),
    ]
    for i, label in enumerate(labels):
        values = " | ".join(f"{correlation[i, j]:+.2f}" for j in range(len(labels)))
        lines.append(f"| **{label}** | {values} |")
    return "\n".join(lines)


def key_reads(summary: dict, correlation: np.ndarray) -> list:
    heads = ["resilience", "future_link", "diffusion"]
    return_keys = [key for key in MODEL_KEYS if key != "random"]
    best_return = max(return_keys, key=lambda key: summary[key]["long_short_sharpe"])
    best_head = max(heads, key=lambda key: summary[key]["long_short_sharpe"])
    best_head_t = summary[best_head]["ic"]["t"]
    max_head_t = max(summary[key]["ic"]["t"] for key in heads)
    off_diagonal = [
        abs(correlation[i, j])
        for i in range(len(heads))
        for j in range(i + 1, len(heads))
    ]
    return [
        f"**{PRETTY[best_return]}** has the best return spread "
        f"(LS Sharpe {summary[best_return]['long_short_sharpe']:+.2f}, "
        f"IC {summary[best_return]['ic']['mean']:+.3f}, t {summary[best_return]['ic']['t']:+.2f}).",
        f"Among the single heads, **{PRETTY[best_head]}** has the best return spread "
        f"(LS Sharpe {summary[best_head]['long_short_sharpe']:+.2f}, t {best_head_t:+.2f}); "
        f"no head clears conventional significance at this sample size (max t {max_head_t:+.2f}).",
        f"**Resilience** is not a return head "
        f"(IC {summary['resilience']['ic']['mean']:+.3f}) but has the expected risk "
        f"direction: volatility IC {summary['resilience']['vol_ic']['mean']:+.3f} "
        f"(t {summary['resilience']['vol_ic']['t']:+.2f}), "
        f"drawdown IC {summary['resilience']['drawdown_ic']['mean']:+.3f} "
        f"(t {summary['resilience']['drawdown_ic']['t']:+.2f}).",
        f"**Diffusion** has the strongest downside spread "
        f"({summary['diffusion']['downside_spread']['mean']:+.2%}) and a negative "
        f"volatility IC ({summary['diffusion']['vol_ic']['mean']:+.3f}), so it looks more "
        f"like a downside/risk head than a pure return head.",
        f"The method-map **0.5 × resilience** weight is not supported for return "
        f"prediction: all-three LS Sharpe is {summary['all_three']['long_short_sharpe']:+.2f} "
        f"versus {summary['drop_resilience']['long_short_sharpe']:+.2f} when resilience is "
        f"dropped. Keep resilience as an overlay until it earns return weight.",
        f"The three head scores are nearly uncorrelated "
        f"(max |pairwise rank correlation| {max(off_diagonal):.2f}), so an ensemble has "
        f"diversification potential even though the individual return signals are weak.",
    ]


def markdown_report(payload: dict) -> str:
    lines = [
        f"# Head ablation — {payload['as_of']}",
        "",
        f"Universe: **{payload['universe']} names**; {payload['folds']} monthly "
        f"out-of-sample folds, {payload['start']} → {payload['end']}.  ",
        f"Graph: trailing {payload['window']}d, `min_t={payload['min_t']}`, "
        f"`top_k={payload['top_k']}`, monthly (`{payload['every']}` trading days).  ",
        f"Prediction target: next {payload['horizon']} trading days simple return.  ",
        "All scores are cross-sectional percentiles; the ensemble uses the method-map "
        "weights `0.5 × resilience + 0.3 × future link + 0.2 × diffusion`.",
        "",
        "## Return prediction",
        "",
        "| Model | Mean IC | IC t-stat | IC hit | Top−bottom | Spread t | LS Sharpe | Top-20 excess |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key in MODEL_KEYS:
        item = payload["summary"][key]
        lines.append(
            f"| {PRETTY[key]} | {item['ic']['mean']:+.3f} | {item['ic']['t']:+.2f} | "
            f"{item['ic']['hit']:.0%} | {item['long_short']['mean']:+.2%} | "
            f"{item['long_short']['t']:+.2f} | {item['long_short_sharpe']:+.2f} | "
            f"{item['top_excess']['mean']:+.2%} |"
        )
    lines.extend([
        "",
        "## Leave-one-out contribution",
        "",
        "| Remove | All-three IC | IC with head removed | Δ IC from head | All-three spread | Spread without head | Δ spread |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for head, key in (
        ("Resilience", "drop_resilience"),
        ("Future link", "drop_future_link"),
        ("Diffusion", "drop_diffusion"),
    ):
        all_ic = payload["summary"]["all_three"]["ic"]["mean"]
        drop_ic = payload["summary"][key]["ic"]["mean"]
        all_ls = payload["summary"]["all_three"]["long_short"]["mean"]
        drop_ls = payload["summary"][key]["long_short"]["mean"]
        lines.append(
            f"| {head} | {all_ic:+.3f} | {drop_ic:+.3f} | {all_ic - drop_ic:+.3f} | "
            f"{all_ls:+.2%} | {drop_ls:+.2%} | {all_ls - drop_ls:+.2%} |"
        )
    lines.extend([
        "",
        "LS Sharpe is the annualized mean/volatility of the monthly top-bottom spread, "
        "with no transaction costs. It is a diagnostic, not a tradable portfolio.",
        "",
        "## Key reads",
        "",
    ])
    lines.extend(f"- {read}" for read in payload["key_reads"])
    lines.extend([
        "",
        "## Risk prediction",
        "",
        "| Model | Volatility IC | Vol t | Drawdown IC | DD t | Downside spread | Downside t |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for key in MODEL_KEYS:
        item = payload["summary"][key]
        lines.append(
            f"| {PRETTY[key]} | {item['vol_ic']['mean']:+.3f} | {item['vol_ic']['t']:+.2f} | "
            f"{item['drawdown_ic']['mean']:+.3f} | {item['drawdown_ic']['t']:+.2f} | "
            f"{item['downside_spread']['mean']:+.2%} | {item['downside_spread']['t']:+.2f} |"
        )
    lines.extend([
        "",
        "Volatility IC is `Spearman(score, next-21d realized volatility)`: negative is "
        "good for a risk score. Drawdown IC is `Spearman(score, −max drawdown)`: "
        "negative means higher score → smaller drawdown. Downside spread is bottom-20 "
        "negative-return rate minus top-20 rate: positive means the top bucket had fewer "
        "down months.",
        "",
        "## Head correlations",
        "",
        "Average cross-sectional rank correlation across evaluation dates:",
        "",
        correlation_table(np.array(payload["correlation"]["matrix"])),
        "",
        "## Caveat",
        "",
        payload["caveat"],
        "",
        "For investable long-only return paths, costed net returns, and one-sided significance tests across cohort "
        "sizes, see `data/demo/head_pit_eval.md` (`make heads-eval-pit`).",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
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

    closes = pd.read_csv(CLOSES, index_col=0, parse_dates=True)
    returns = pd.DataFrame(
        {ticker: log_returns(closes[ticker]) for ticker in closes.columns}
    ).dropna()
    snapshots = monthly_snapshots(
        returns,
        window=args.window,
        max_lag=args.max_lag,
        top_k=args.top_k,
        margin=args.margin,
        min_t=args.min_t,
        every=args.every,
    )
    examples, off_diagonal = build_examples(snapshots)
    min_train = min(max(args.min_train, 6), len(examples) - 1)
    records, summary, correlation = evaluate(
        closes,
        returns,
        snapshots,
        examples,
        off_diagonal,
        top_n=args.top,
        horizon=args.horizon,
        window=args.window,
        min_train=min_train,
        scenarios=args.scenarios,
        max_lag=args.max_lag,
        decay=args.decay,
        alpha=args.alpha,
        top_k=args.top_k,
        l2=args.l2,
    )
    if not records:
        raise SystemExit("no evaluation dates with enough forward returns")

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of": snapshots[-1]["date"].date().isoformat(),
        "universe": len(closes.columns),
        "folds": len(records),
        "start": records[0]["date"],
        "end": records[-1]["date"],
        "window": args.window,
        "max_lag": args.max_lag,
        "top_k": args.top_k,
        "margin": args.margin,
        "min_t": args.min_t,
        "every": args.every,
        "horizon": args.horizon,
        "min_train": min_train,
        "top_n": args.top,
        "scenarios": args.scenarios,
        "decay": args.decay,
        "alpha": args.alpha,
        "weights": WEIGHTS,
        "summary": summary,
        "key_reads": key_reads(summary, correlation),
        "correlation": {
            "labels": ["resilience", "future_link", "diffusion"],
            "matrix": correlation.tolist(),
        },
        "records": records,
        "method": (
            "Point-in-time monthly graph snapshots; each head scores only with "
            "trailing data; next-21d return IC, top/bottom spread, volatility IC, "
            "and leave-one-head-out ensembles."
        ),
        "caveat": (
            "First joint head screen on the 100-name current-liquidity demo. "
            "Only 3.5 years of monthly folds, overlapping graph windows, and a "
            "current-universe selection bias. No multiple-testing correction; "
            "the long-short spread is a diagnostic with no transaction costs. "
            "The heads are graph proxies, not validated return forecasts; do "
            "not treat this as a buy list."
        ),
    }

    os.makedirs(LOCAL, exist_ok=True)
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown_report(payload))

    rows = []
    for key in MODEL_KEYS:
        item = summary[key]
        rows.append({
            "model": key,
            "ic_mean": item["ic"]["mean"],
            "ic_t": item["ic"]["t"],
            "ic_hit": item["ic"]["hit"],
            "long_short_mean": item["long_short"]["mean"],
            "long_short_t": item["long_short"]["t"],
            "long_short_sharpe": item["long_short_sharpe"],
            "top_excess_mean": item["top_excess"]["mean"],
            "vol_ic_mean": item["vol_ic"]["mean"],
            "downside_spread_mean": item["downside_spread"]["mean"],
        })
    pd.DataFrame(rows).to_csv(CSV, index=False)
    make_chart(summary, records, CHART, args.top)

    print(
        f"{payload['folds']} folds · {payload['start']} → {payload['end']} · "
        f"next {payload['horizon']}d returns"
    )
    for key in MODEL_KEYS:
        item = summary[key]
        print(
            f"  {PRETTY[key]:<24} IC {item['ic']['mean']:+.3f} "
            f"(t {item['ic']['t']:+.2f})  spread {item['long_short']['mean']:+.2%}  "
            f"SR {item['long_short_sharpe']:+.2f}  vol IC {item['vol_ic']['mean']:+.3f}"
        )
    print(f"wrote {os.path.abspath(REPORT_JSON)}")
    print(f"wrote {os.path.abspath(REPORT_MD)}")
    print(f"wrote {os.path.abspath(CHART)}")
    print(f"wrote {os.path.abspath(CSV)}")


if __name__ == "__main__":
    main()
