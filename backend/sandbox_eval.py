"""Sandbox evaluation for the pre-registered future-link research hypotheses.

This module does not change the locked prospective ledger. It reads the
historical point-in-time report (and the optional ``--sandbox`` variant report),
splits the folds into development / validation / holdout, and applies the
selection rules in ``SANDBOX_PROTOCOL.md``:

* incremental net excess versus the momentum baseline,
* style-factor-neutral alpha (market, momentum, low-vol, low-downside),
* a deflated Sharpe probability that counts every logged trial,
* sign consistency across splits and the 200-name cohort.

Run after ``head_pit_eval.py --sandbox``::

    make sandbox-run   # refresh data/demo/head_pit_sandbox.json
    make sandbox-eval  # write data/demo/sandbox_eval.{md,json}
"""

from __future__ import annotations

import glob
import json
import os
from datetime import datetime, timezone

import numpy as np
from scipy import stats

try:  # flat imports when run from backend/
    from head_pit_eval import (
        MODEL_KEYS,
        MODEL_LABELS,
        SANDBOX_LABELS,
        SANDBOX_MODEL_KEYS,
        block_summary,
        paired_comparison,
        return_summary,
    )
except ImportError:  # package import
    from .head_pit_eval import (
        MODEL_KEYS,
        MODEL_LABELS,
        SANDBOX_LABELS,
        SANDBOX_MODEL_KEYS,
        block_summary,
        paired_comparison,
        return_summary,
    )

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
SANDBOX_PATH = os.path.join(DEMO, "head_pit_sandbox.json")
MAIN_REPORT = os.path.join(DEMO, "head_pit_eval.json")
REPORT_JSON = os.path.join(DEMO, "sandbox_eval.json")
REPORT_MD = os.path.join(DEMO, "sandbox_eval.md")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
COHORT_200 = os.path.join(DEMO, "head_pit_eval_200.json")

PROTOCOL = "head-sandbox-v1"
COST = "10"
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
)
CANDIDATES = tuple(MODEL_KEYS[:2]) + SANDBOX_MODEL_KEYS
MIN_EFFECT = 0.0030          # +0.30% per month versus momentum
MAX_P = 0.05                 # one-sided, one primary claim per candidate
MIN_DSR = 0.95               # deflated Sharpe probability
MIN_ALPHA_T = 1.645          # one-sided 5% on style-neutral alpha
LABELS = {**MODEL_LABELS, **SANDBOX_LABELS, "universe": "Equal-weight universe"}


def load_json(path: str) -> dict:
    with open(path) as handle:
        return json.load(handle)


def split_records(records: list[dict]) -> dict[str, list[dict]]:
    """Slice folds by the frozen development / validation / holdout dates."""
    parts: dict[str, list[dict]] = {}
    for name, start, end in SPLITS:
        parts[name] = [
            record for record in records
            if start <= record["date"] <= end
        ]
    return parts


def net_excess(records: list[dict], model: str, cost: str = COST) -> np.ndarray:
    return np.asarray(
        [record["models"][model]["net_top_excess"][cost] for record in records],
        dtype=float,
    )


def net_return(records: list[dict], model: str, cost: str = COST) -> np.ndarray:
    return np.asarray(
        [record["models"][model]["net_top_return"][cost] for record in records],
        dtype=float,
    )


def paired_momentum(records: list[dict], model: str, seed: int) -> dict:
    return paired_comparison(records, model, "momentum_126_skip21", "net_top_excess", COST, seed)


def segment_metrics(records: list[dict], model: str, seed: int) -> dict:
    """Net return path plus the paired momentum comparison for one split."""
    excess = net_excess(records, model)
    path = return_summary(net_return(records, model).tolist(), seed=seed)
    test = block_summary(excess.tolist(), seed=seed + 1, block=6)
    pair = paired_momentum(records, model, seed + 2)
    return {
        "folds": len(records),
        "net_cagr": path["cagr"],
        "net_sharpe": path["sharpe"],
        "net_max_drawdown": path["max_drawdown"],
        "net_excess_mean": test["mean"],
        "net_excess_p1": test["p_one_sided"],
        "vs_momentum_mean": pair["mean"],
        "vs_momentum_p1": pair["p_positive"],
        "vs_momentum_ci95": pair["ci95"],
    }


def factor_alpha(records: list[dict], model: str) -> dict:
    """Intercept from regressing net excess on available price-based styles.

    Factors are the equal-weight market return and the long-short spreads of
    the momentum, low-volatility, and low-downside baselines. Size and value
    factors are not available in this data contract, so this is a style-neutral
    alpha, not a full Fama-French alpha.
    """
    y = net_excess(records, model)
    factors = {
        "market": np.asarray([r["universe_return"] for r in records], dtype=float),
        "momentum": np.asarray([r["models"]["momentum_126_skip21"]["top_bottom_return"] for r in records], dtype=float),
        "low_vol": np.asarray([r["models"]["low_volatility"]["top_bottom_return"] for r in records], dtype=float),
        "low_downside": np.asarray([r["models"]["low_downside_frequency"]["top_bottom_return"] for r in records], dtype=float),
    }
    design = np.column_stack([np.ones(len(y))] + [factors[name] for name in factors])
    beta, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
    residual = y - design @ beta
    dof = max(len(y) - rank, 1)
    sigma2 = float(residual @ residual) / dof
    covariance = sigma2 * np.linalg.pinv(design.T @ design)
    standard_error = float(np.sqrt(max(covariance[0, 0], 1e-18)))
    total = float(((y - y.mean()) ** 2).sum())
    r_squared = 1.0 - float(residual @ residual) / total if total > 0 else 0.0
    return {
        "alpha": float(beta[0]),
        "alpha_t": float(beta[0] / standard_error),
        "r_squared": float(r_squared),
        "n": len(y),
        "rank": int(rank),
        "factors": list(factors),
    }


def deflated_sharpe(values: np.ndarray, trial_sharpes: list[float]) -> dict:
    """Bailey/López de Prado deflated Sharpe probability.

    ``values`` are per-fold net excess returns; ``trial_sharpes`` are the
    per-fold Sharpe ratios of every trial in the ledger. ``sr0`` is the
    expected maximum Sharpe under the null given that search.
    """
    x = np.asarray(values, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 3 or float(x.std(ddof=1)) == 0.0:
        return {"sharpe": 0.0, "sr0": 0.0, "dsr": 0.0, "psr": 0.0, "n": n, "trials": len(trial_sharpes)}
    sharpe = float(x.mean() / x.std(ddof=1))
    skew = float(stats.skew(x))
    kurtosis = float(stats.kurtosis(x, fisher=False))
    trials = max(len(trial_sharpes), 1)
    dispersion = float(np.var(trial_sharpes, ddof=1)) if trials > 1 else 0.0
    if not np.isfinite(dispersion) or dispersion <= 0:
        dispersion = 1.0 / n
    gamma = 0.5772156649015329
    if trials > 1:
        expected_max = (1.0 - gamma) * stats.norm.ppf(1.0 - 1.0 / trials) + gamma * stats.norm.ppf(
            1.0 - 1.0 / (trials * np.e)
        )
        sr0 = float(np.sqrt(dispersion) * expected_max)
    else:
        sr0 = 0.0
    denominator = float(np.sqrt(max(1.0 - skew * sharpe + ((kurtosis - 1.0) / 4.0) * sharpe**2, 1e-12)))
    scale = np.sqrt(n - 1) / denominator
    return {
        "sharpe": sharpe,
        "sr0": sr0,
        "dsr": float(stats.norm.cdf((sharpe - sr0) * scale)),
        "psr": float(stats.norm.cdf(sharpe * scale)),
        "skew": skew,
        "kurtosis": kurtosis,
        "n": n,
        "trials": trials,
    }


def empty_log() -> dict:
    return {
        "protocol": PROTOCOL,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": "Append-only trial ledger. Every variant inspected on historical data belongs here.",
        "trials": [],
    }


def trial_id(scope: str, model: str) -> str:
    return f"{scope}:{model}"


def seed_trials(log: dict) -> dict:
    """Add existing report variants once so multiple testing is counted."""
    known = {trial["id"] for trial in log["trials"]}
    for path in sorted(glob.glob(os.path.join(DEMO, "head_pit_eval*.json"))):
        try:
            payload = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        scope = os.path.splitext(os.path.basename(path))[0]
        records = payload.get("records") or []
        if not records:
            continue
        available = {
            name for name in records[0]["models"]
            if "net_top_excess" in records[0]["models"][name]
        }
        for model in MODEL_KEYS:
            identifier = trial_id(scope, model)
            if identifier in known or model not in available:
                continue
            values = net_excess(records, model)
            log["trials"].append({
                "id": identifier,
                "family": "historical",
                "scope": scope,
                "model": model,
                "label": LABELS.get(model, model),
                "folds": len(values),
                "sharpe": float(values.mean() / values.std(ddof=1)) if len(values) > 2 and values.std(ddof=1) > 0 else 0.0,
                "mean_excess": float(values.mean()),
            })
            known.add(identifier)
        identifier = trial_id(scope, "universe")
        if identifier not in known:
            values = np.asarray([r["universe_return"] for r in records], dtype=float)
            log["trials"].append({
                "id": identifier,
                "family": "benchmark",
                "scope": scope,
                "model": "universe",
                "label": LABELS["universe"],
                "folds": len(values),
                "sharpe": float(values.mean() / values.std(ddof=1)) if len(values) > 2 and values.std(ddof=1) > 0 else 0.0,
                "mean_excess": float(values.mean()),
            })
            known.add(identifier)
    return log


def append_candidates(log: dict, records: list[dict], scope: str) -> dict:
    known = {trial["id"] for trial in log["trials"]}
    available = set(records[0]["models"]) if records else set()
    for model in SANDBOX_MODEL_KEYS:
        identifier = trial_id(scope, model)
        if identifier in known or model not in available:
            continue
        values = net_excess(records, model)
        log["trials"].append({
            "id": identifier,
            "family": "sandbox",
            "scope": scope,
            "model": model,
            "label": LABELS.get(model, model),
            "folds": len(values),
            "sharpe": float(values.mean() / values.std(ddof=1)) if len(values) > 2 and values.std(ddof=1) > 0 else 0.0,
            "mean_excess": float(values.mean()),
        })
        known.add(identifier)
    return log


def cohort_pair_mean(path: str, model: str) -> float | None:
    if not os.path.exists(path):
        return None
    try:
        records = load_json(path).get("records") or []
    except (OSError, json.JSONDecodeError):
        return None
    if not records:
        return None
    model_names = {key for key in records[0]["models"]}
    if model not in model_names:
        return None
    holdout = split_records(records)["holdout"]
    if not holdout:
        return None
    return float(paired_momentum(holdout, model, 4242)["mean"])


def evaluate_candidate(records: list[dict], model: str, trial_sharpes: list[float]) -> dict:
    parts = split_records(records)
    segments = {}
    for offset, (name, _, _) in enumerate(SPLITS):
        subset = parts[name]
        segments[name] = (
            segment_metrics(subset, model, seed=9100 + offset)
            if len(subset) > 2 else None
        )
    holdout = parts["holdout"]
    if len(holdout) < 3:
        return {"model": model, "label": LABELS.get(model, model), "verdict": "fail", "reason": "insufficient holdout folds"}
    holdout_alpha = factor_alpha(holdout, model)
    holdout_pair = paired_momentum(holdout, model, 9300)
    dsr = deflated_sharpe(net_excess(holdout, model), trial_sharpes)
    wide = cohort_pair_mean(COHORT_200, model)
    checks = {
        "effect": holdout_pair["mean"] >= MIN_EFFECT,
        "p_value": holdout_pair["p_positive"] < MAX_P,
        "deflated_sharpe": dsr["dsr"] >= MIN_DSR,
        "factor_alpha": holdout_alpha["alpha_t"] >= MIN_ALPHA_T and holdout_alpha["alpha"] > 0,
        "sign_consistency": all(
            segment is not None and segment["vs_momentum_mean"] > 0
            for segment in (segments["development"], segments["validation"])
        ),
        "wide_cohort": wide is not None and wide >= 0.0,
    }
    failed = [name for name, passed in checks.items() if not passed]
    return {
        "model": model,
        "label": LABELS.get(model, model),
        "segments": segments,
        "holdout_alpha": holdout_alpha,
        "holdout_vs_momentum": holdout_pair,
        "deflated_sharpe": dsr,
        "wide_cohort_vs_momentum": wide,
        "checks": checks,
        "verdict": "pass" if not failed else "fail",
        "failed_checks": failed,
    }


def _fmt_pct(value: float | None, digits: int = 2) -> str:
    return "—" if value is None else f"{value * 100:+.{digits}f}%"


def _fmt_p(value: float | None) -> str:
    if value is None:
        return "—"
    return "<0.001" if value < 0.001 else f"{value:.3f}"


def markdown(payload: dict) -> str:
    lines = [
        "# Future-link sandbox evaluation",
        "",
        f"Protocol `{payload['protocol']}`; generated {payload['generated_at']}. "
        f"Folds: {payload['folds']} ({payload['start']} → {payload['end']}).",
        "",
        "The locked `three-head-forward-v4` ledger is untouched. This report is an "
        "exploratory development gate and must not be pooled with the prospective result.",
        "",
        "## Frozen split",
        "",
        "| Split | Start | End | Folds |",
        "|---|---|---|---:|",
    ]
    for name, start, end in SPLITS:
        lines.append(f"| {name} | {start} | {end} | {payload['split_folds'].get(name, 0)} |")
    lines.extend([
        "",
        "## Gate results",
        "",
        "A candidate passes only if **all** checks pass on the holdout: incremental net "
        f"excess versus momentum ≥ {MIN_EFFECT:+.2%}/mo, one-sided p < {MAX_P}, deflated "
        f"Sharpe ≥ {MIN_DSR}, style-neutral alpha t ≥ {MIN_ALPHA_T}, positive in development "
        "and validation, and non-negative on the 200-name cohort.",
        "",
        "| Candidate | Holdout vs momentum | p1 | Alpha | Alpha t | Deflated Sharpe | Verdict |",
        "|---|---:|---:|---:|---:|---:|---|",
    ])
    for item in payload["candidates"]:
        if item["verdict"] == "not_run":
            lines.append(f"| {item['label']} | — | — | — | — | — | **not run** |")
            continue
        pair = item.get("holdout_vs_momentum") or {}
        alpha = item.get("holdout_alpha") or {}
        dsr = item.get("deflated_sharpe") or {}
        lines.append(
            f"| {item['label']} | {_fmt_pct(pair.get('mean'))} | {_fmt_p(pair.get('p_positive'))} | "
            f"{_fmt_pct(alpha.get('alpha'))} | {alpha.get('alpha_t', float('nan')):+.2f} | "
            f"{dsr.get('dsr', float('nan')):.3f} | **{item['verdict']}**"
        )
    lines.append("")
    for item in payload["candidates"]:
        if item["verdict"] == "pass":
            continue
        if item["verdict"] == "not_run":
            lines.append(f"- `{item['label']}` was not run: {item.get('reason', 'unavailable')}.")
            continue
        lines.append(f"- `{item['label']}` failed: {', '.join(item.get('failed_checks', []))}.")
    lines.extend([
        "",
        "## Split detail",
        "",
        "| Candidate | Split | Folds | Net CAGR | Net Sharpe | Net excess/mo | p1 | vs momentum/mo | p1 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for item in payload["candidates"]:
        for name, segment in item.get("segments", {}).items():
            if segment is None:
                lines.append(f"| {item['label']} | {name} | 0 | — | — | — | — | — | — |")
                continue
            lines.append(
                f"| {item['label']} | {name} | {segment['folds']} | {_fmt_pct(segment['net_cagr'])} | "
                f"{segment['net_sharpe']:+.2f} | {_fmt_pct(segment['net_excess_mean'])} | "
                f"{_fmt_p(segment['net_excess_p1'])} | {_fmt_pct(segment['vs_momentum_mean'])} | "
                f"{_fmt_p(segment['vs_momentum_p1'])} |"
            )
    lines.extend([
        "",
        "## Factor-neutral alpha (holdout)",
        "",
        "Factors: equal-weight market, momentum long-short, low-volatility long-short, "
        "low-downside long-short. Size and value are unavailable in this data contract.",
        "",
        "| Candidate | Alpha/mo | t | R² | Rank |",
        "|---|---:|---:|---:|---:|",
    ])
    for item in payload["candidates"]:
        alpha = item.get("holdout_alpha") or {}
        lines.append(
            f"| {item['label']} | {_fmt_pct(alpha.get('alpha'))} | {alpha.get('alpha_t', float('nan')):+.2f} | "
            f"{alpha.get('r_squared', float('nan')):.2f} | {alpha.get('rank', '—')} |"
        )
    lines.extend([
        "",
        "## Multiple-testing ledger",
        "",
        f"{payload['trial_count']} historical trials are counted in the deflated-Sharpe "
        "null. The list is in `data/demo/experiment_log.json`; it is append-only.",
        "",
        payload["caveat"],
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    if os.path.exists(SANDBOX_PATH):
        source = SANDBOX_PATH
    else:
        source = MAIN_REPORT
        print(
            f"{os.path.basename(SANDBOX_PATH)} is missing; evaluating the standard historical "
            "report. Sandbox-only variants (H2) require `make sandbox-run` with a rebuilt panel."
        )
    if not os.path.exists(source):
        raise SystemExit(f"{source} is missing. Run `make heads-eval-pit` first.")
    payload = load_json(source)
    records = payload["records"]
    parts = split_records(records)
    available_models = set(records[0]["models"])

    log = load_json(LOG_PATH) if os.path.exists(LOG_PATH) else empty_log()
    log = seed_trials(log)
    log = append_candidates(log, records, "head_pit_sandbox")
    trial_sharpes = [float(trial["sharpe"]) for trial in log["trials"]]

    candidates = []
    for model in CANDIDATES:
        if model not in available_models:
            candidates.append({
                "model": model,
                "label": LABELS.get(model, model),
                "segments": {},
                "verdict": "not_run",
                "reason": "variant scores require a sandbox rerun with a rebuilt market panel",
                "failed_checks": [],
            })
            continue
        candidates.append(evaluate_candidate(records, model, trial_sharpes))
    result = {
        "protocol": PROTOCOL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": os.path.relpath(source, ROOT),
        "folds": len(records), "start": records[0]["date"], "end": records[-1]["date"],
        "split_folds": {name: len(parts[name]) for name, _, _ in SPLITS},
        "candidates": candidates,
        "trial_count": len(log["trials"]),
        "trial_sharpes": trial_sharpes,
        "caveat": (
            "Retrospective split, not a blind holdout: earlier reports inspected overlapping "
            "dates. Use this gate to reject weak candidates, never to promote one on its own. "
            "A passing candidate still requires a fresh prospective protocol."
        ),
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(LOG_PATH, "w") as handle:
        json.dump(log, handle, indent=2)
    with open(REPORT_JSON, "w") as handle:
        json.dump(result, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(result))

    print(f"Sandbox evaluation: {len(records)} folds; trial ledger {len(log['trials'])}")
    for item in candidates:
        if item["verdict"] == "not_run":
            print(f"  {item['label']:<38} NOT RUN ({item.get('reason', 'unavailable')})")
            continue
        pair = item["holdout_vs_momentum"]
        print(
            f"  {item['label']:<38} holdout vs momentum {pair['mean']:+.2%}/mo "
            f"(p1 {pair['p_positive']:.3f})  DSR {item['deflated_sharpe']['dsr']:.3f}  "
            f"{item['verdict'].upper()}"
        )
    print(f"Wrote {REPORT_MD}\nWrote {REPORT_JSON}\nWrote {LOG_PATH}")


if __name__ == "__main__":
    main()
