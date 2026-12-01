"""Structured lead-lag re-search: change how leaders and laggers are defined.

Protocol ``lead-lag-search-v1``.

The earlier gap-filler tests used one definition of leadership: residual
return correlation at lags 1-3, thresholded, top-3 edges, global PageRank.  This
module holds the evaluation fixed and searches a structured set of *definitions*
instead:

Directions (how a leader is identified)
    resid, raw, rank, volscaled, ownlag, sector, volume, range, overnight,
    downside, tail

Scores (how a leader/lagger is used)
    pagerank, out_strength, out_degree, net_lead, eigenvector, hits_hub,
    hits_auth, reverse_pagerank, catchup_1/5/21, peer_momentum_21,
    leader_momentum_5, leader_reversal_21, follower_reversal_21,
    catchup_vol, catchup_above20

Evaluation is fixed: weekly grid, off-GSB dates only (the gap-filler regime),
top-10 long-only, 21-session hold, 20 bps round trip, excess over the PIT
equal-weight universe.  Development + validation is the selection window; the
holdout is reported.  A random-10 basket and the known rebound basket are
included on the same dates.

Stage A fixes the graph at 126 sessions, lag 3, top-3 edges, all connections.
Its first run did not jitter exact score ties; the apparent reverse-PageRank
result was a mega-cap/liquidity artifact.  It is retained as the first screen,
but the authoritative corrected passes are ``lead_lag_redefine.py`` and
``lead_lag_peer_robust.py``.

Run from backend/:

    ../venv/bin/python lead_lag_search.py
    ../venv/bin/python lead_lag_search.py --max-dates 20   # smoke test
"""

from __future__ import annotations

import argparse
import json
import os
import pickle

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    import buy_screener as bs
    import frequent_signal as fs
    import graph_variants as gv
    import novel_gap_methods as ngm
    import timed_stock_signal as ts
    from formulas import pagerank
    from head_pit_eval import forward_targets
    from panel import load_market_data
except ImportError:  # package import
    from . import buy_screener as bs
    from . import frequent_signal as fs
    from . import graph_variants as gv
    from . import novel_gap_methods as ngm
    from . import timed_stock_signal as ts
    from .formulas import pagerank
    from .head_pit_eval import forward_targets
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "lead_lag_search.json")
REPORT_MD = os.path.join(DEMO, "lead_lag_search.md")
CACHE_PATH = os.path.join(ROOT, ".local", "lead_lag_stage_a_records.pkl")

PROTOCOL = "lead-lag-search-v1"
START = fs.START
STEP = fs.STEP
HORIZON = fs.HORIZON
TOP_N = fs.TOP_N
COST = fs.ROUND_TRIP_COST
SEED = 20261126
MIN_OBS = 30
WINDOW = 126
LAG = 3
TOP_K = 3
MIN_T = 2.5
MARGIN = 0.05

DIRECTIONS = (
    "resid", "raw", "rank", "volscaled", "ownlag", "sector",
    "volume", "range", "overnight", "downside", "tail",
)
SCORES = (
    "pagerank", "out_strength", "out_degree", "net_lead", "eigenvector",
    "hits_hub", "hits_auth", "reverse_pagerank", "catchup_1", "catchup_5",
    "catchup_21", "peer_momentum_21", "leader_momentum_5",
    "leader_reversal_21", "follower_reversal_21", "catchup_vol",
    "catchup_above20",
)
STRATEGIES = tuple(f"{direction}__{score}" for direction in DIRECTIONS for score in SCORES)


# ---------------------------------------------------------------------------
# Lead matrices


def _corr_t(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pairwise correlation/t-stat of leader columns in ``a`` with follower columns in ``b``."""
    a = a - a.mean(axis=0)
    b = b - b.mean(axis=0)
    length = len(a)
    denom = np.outer(a.std(axis=0, ddof=1), b.std(axis=0, ddof=1)) * max(1, length - 1)
    corr = np.zeros((a.shape[1], b.shape[1]))
    np.divide(a.T @ b, denom, out=corr, where=denom != 0)
    safe = np.clip(corr, -1.0 + 1e-12, 1.0 - 1e-12)
    with np.errstate(divide="ignore", invalid="ignore"):
        t_stat = safe * np.sqrt((length - 2) / (1 - safe ** 2))
    t_stat = np.nan_to_num(t_stat, nan=0.0, posinf=np.inf, neginf=0.0)
    return corr, t_stat


def lead_matrix_pair(leader: pd.DataFrame, follower: pd.DataFrame, lag: int) -> tuple[np.ndarray, np.ndarray]:
    """``lead[i, j]`` = leader ``i`` at t-k predicts follower ``j`` at t."""
    common = leader.index.intersection(follower.index)
    a_panel = leader.loc[common].dropna(axis=1, how="all").fillna(0.0)
    b_panel = follower.loc[common, a_panel.columns].fillna(0.0)
    Xa, Xb = a_panel.to_numpy(float), b_panel.to_numpy(float)
    n = Xa.shape[1]
    lead = np.zeros((n, n))
    strength = np.zeros((n, n))
    for k in range(1, lag + 1):
        if k > len(Xa) - 2:
            break
        corr, t_stat = _corr_t(Xa[:-k], Xb[k:])
        better = t_stat > strength
        strength[better] = t_stat[better]
        lead[better] = corr[better]
    return lead, strength


def lead_matrix_conditional(panel: pd.DataFrame, lag: int, mode: str) -> tuple[np.ndarray, np.ndarray]:
    """Leader -> follower lead conditional on the leader's own signal state.

    The per-leader mask is vectorized as a weight matrix, so the whole
    leader-by-follower conditional correlation is one einsum per lag rather than
    a Python loop over 200 leaders.
    """
    data = panel.dropna(axis=1, how="all").fillna(0.0)
    X = data.to_numpy(float)
    n = X.shape[1]
    lead = np.zeros((n, n))
    strength = np.zeros((n, n))
    for k in range(1, lag + 1):
        if k > len(X) - 2:
            break
        a, b = X[:-k], X[k:]
        if mode == "downside":
            weights = (a < 0).astype(float)
        elif mode == "tail":
            scale = np.nanstd(a, axis=0)
            weights = (np.abs(a) > np.maximum(1e-12, scale)).astype(float)
        else:
            continue
        sum_w = weights.sum(axis=0)
        valid = sum_w > MIN_OBS
        sw = np.where(valid, sum_w, np.nan)
        mean_a = (weights * a).sum(axis=0) / sw
        mean_b = (weights.T @ b) / sw[:, None]
        sum_ab = np.einsum("ti,ti,tj->ij", weights, a, b, optimize=True)
        cov = (sum_ab - sw[:, None] * mean_a[:, None] * mean_b) / (sw[:, None] - 1)
        var_a = ((weights * a * a).sum(axis=0) - sw * mean_a ** 2) / (sw - 1)
        var_b = ((weights.T @ (b * b)) - sw[:, None] * mean_b ** 2) / (sw[:, None] - 1)
        denom = np.sqrt(np.maximum(var_a, 0.0))[:, None] * np.sqrt(np.maximum(var_b, 0.0))
        corr = np.zeros((n, n))
        np.divide(cov, denom, out=corr, where=denom > 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            t_stat = corr * np.sqrt((sw[:, None] - 2) / (1 - corr ** 2))
        corr = np.nan_to_num(corr, nan=0.0, posinf=0.0, neginf=0.0)
        t_stat = np.nan_to_num(t_stat, nan=0.0, posinf=np.inf, neginf=0.0)
        t_stat[~valid, :] = 0.0
        corr[~valid, :] = 0.0
        better = t_stat > strength
        strength[better] = t_stat[better]
        lead[better] = corr[better]
    return lead, strength


# ---------------------------------------------------------------------------
# Panels and scores


def _ownlag_residual(panel: pd.DataFrame, market: pd.Series) -> pd.DataFrame:
    out = panel.copy()
    m = market.to_numpy(float)
    for name in panel.columns:
        y = panel[name].to_numpy(float)
        x = np.column_stack([np.ones(len(y)), np.roll(y, 1), m])
        x[0, 1] = np.nan
        mask = np.isfinite(y) & np.isfinite(x).all(axis=1)
        if int(mask.sum()) > 10:
            coef = np.linalg.lstsq(x[mask], y[mask], rcond=None)[0]
            out[name] = y - x @ coef
    return out


def _sector_residual(panel: pd.DataFrame, labels: pd.Series, cross_logret: pd.DataFrame) -> pd.DataFrame:
    values = {}
    for name in panel.columns:
        label = labels.get(name)
        values[name] = (
            cross_logret[label].reindex(panel.index)
            if label in cross_logret.columns
            else pd.Series(0.0, index=panel.index)
        )
    return panel - pd.DataFrame(values, index=panel.index)


def _power_vector(matrix: np.ndarray, iterations: int = 40) -> np.ndarray:
    """Leading non-negative eigenvector by power iteration (fast enough here)."""
    n = matrix.shape[0]
    vector = np.ones(n) / n
    for _ in range(iterations):
        candidate = matrix @ vector
        scale = np.abs(candidate).sum()
        if scale <= 0:
            break
        candidate = candidate / scale
        if np.abs(candidate - vector).sum() < 1e-9:
            return candidate
        vector = candidate
    return vector


def graph_scores(
    A: np.ndarray,
    names: list[str],
    logret: pd.DataFrame,
    prices: pd.DataFrame,
    p: int,
) -> dict[str, pd.Series]:
    r1 = logret[names].iloc[p].fillna(0.0)
    r5 = logret[names].iloc[p - 4 : p + 1].sum()
    r21 = logret[names].iloc[p - 20 : p + 1].sum()
    vol63 = logret[names].iloc[p - 62 : p + 1].std(ddof=1).replace(0, np.nan)
    price_now = prices.iloc[p][names]
    above20 = price_now > prices[names].iloc[p - 19 : p + 1].mean()

    out_strength = pd.Series(A.sum(axis=0), index=names)
    in_strength = pd.Series(A.sum(axis=1), index=names)
    out_degree = pd.Series((A > 0).sum(axis=0), index=names, dtype=float)
    in_degree = pd.Series((A > 0).sum(axis=1), index=names, dtype=float)
    weight = pd.Series(A.sum(axis=1), index=names).replace(0, np.nan)

    eigvec = np.zeros(A.shape[0])
    hub = np.zeros(A.shape[0])
    auth = np.zeros(A.shape[0])
    if np.abs(A).sum() > 0:
        eigvec = np.abs(_power_vector(A))
        if eigvec.max() > 0:
            eigvec = eigvec / eigvec.max()
        hub = np.abs(_power_vector(A.T @ A))
        auth = np.abs(_power_vector(A @ A.T))
        if hub.max() > 0:
            hub = hub / hub.max()
        if auth.max() > 0:
            auth = auth / auth.max()

    leader_r1 = pd.Series((A @ r1.to_numpy(float)) / weight.to_numpy(float), index=names)
    leader_r5 = pd.Series((A @ r5.to_numpy(float)) / weight.to_numpy(float), index=names)
    leader_r21 = pd.Series((A @ r21.to_numpy(float)) / weight.to_numpy(float), index=names)

    return {
        "pagerank": pd.Series(pagerank(A), index=names),
        "out_strength": out_strength,
        "out_degree": out_degree,
        "in_strength": in_strength,
        "in_degree": in_degree,
        "net_lead": out_strength - in_strength,
        "eigenvector": pd.Series(eigvec, index=names),
        "hits_hub": pd.Series(hub, index=names),
        "hits_auth": pd.Series(auth, index=names),
        "reverse_pagerank": -pd.Series(pagerank(A), index=names),
        "catchup_1": leader_r1 - r1,
        "catchup_5": leader_r5 - r5,
        "catchup_21": leader_r21 - r21,
        "peer_momentum_21": leader_r21,
        "leader_momentum_5": out_strength * r5,
        "leader_reversal_21": out_strength * (-r21),
        "follower_reversal_21": in_strength * (-r21),
        "catchup_vol": (leader_r5 - r5) / vol63,
        "catchup_above20": (leader_r5 - r5).where(above20),
    }


# ---------------------------------------------------------------------------
# Records


def _record(p: int, date: pd.Timestamp, strategy: str, basket: float, ew: float,
            spy: float, regime: str) -> dict:
    gross = basket - ew
    return {
        "grid": p,
        "date": str(date.date()),
        "strategy": strategy,
        "fraction": 1.0,
        "basket_return": float(basket),
        "ew_return": float(ew),
        "spy_return": float(spy),
        "gross_excess_ew": float(gross),
        "excess_ew": float(gross - COST),
        "hit": float(gross > 0),
        "regime": regime,
    }


def build_records(data: dict, cross: pd.DataFrame, ohlcv: dict[str, pd.DataFrame],
                  max_dates: int | None = None) -> list[dict]:
    prices, members = data["prices"], data["members"]
    total_returns = data["total_loss_returns"]
    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = ohlcv["close"] * ohlcv["volume"]
    volume = ohlcv["volume"]
    high, low, close = ohlcv["high"], ohlcv["low"], ohlcv["close"]
    open_ = ohlcv["open"]
    volume_panel = np.log(volume.where(volume > 0)).diff()
    range_panel = (high - low) / close.replace(0, np.nan)
    overnight_panel = np.log(open_ / close.shift(1))
    cross_logret = np.log(cross[list(gv.SECTORS) + ["SPY"]]).diff().reindex(prices.index)
    spy_log = np.log(cross["SPY"]).diff().reindex(prices.index)
    timing = _timing_frame(prices)
    rng = np.random.default_rng(SEED)

    start_pos = max(bs.BETA_WINDOW, int(prices.index.searchsorted(pd.Timestamp(START))))
    positions = list(range(start_pos, len(prices.index), STEP))
    if max_dates is not None:
        positions = positions[:max_dates]

    records: list[dict] = []
    for p in positions:
        date = prices.index[p]
        names = fs._universe(p, prices, members, logret, dollar_volume)
        if names is None:
            continue
        targets = forward_targets(total_returns, names, p, HORIZON)
        spy_return = ts._spy_return(cross, date, HORIZON)
        if targets is None or spy_return is None:
            continue
        universe = pd.Series(targets["return"], index=names)
        ew_return = float(universe.mean())
        raw = timing.loc[date, "raw_signal"]
        regime = "gsb" if pd.notna(raw) and bool(raw) else "off"

        window = logret[names].iloc[p - WINDOW + 1 : p + 1]
        market = window.mean(axis=1)
        beta = window.apply(lambda s: s.cov(market) / market.var())
        residual = window - np.outer(market.to_numpy(float), beta.to_numpy(float))
        residual = pd.DataFrame(residual, index=window.index, columns=names)
        rank = window.rank(axis=0)
        volscaled = window.div(window.std(ddof=1).replace(0, np.nan), axis=1)
        ownlag = _ownlag_residual(window, market)
        labels = gv.sector_labels(p, names, logret, cross_logret)
        sector = _sector_residual(window, labels, cross_logret)
        volume_window = volume_panel[names].iloc[p - WINDOW + 1 : p + 1].fillna(0.0)
        range_window = range_panel[names].iloc[p - WINDOW + 1 : p + 1].fillna(0.0)
        overnight_window = overnight_panel[names].iloc[p - WINDOW + 1 : p + 1].fillna(0.0)

        directions = {
            "resid": ("pair", residual, residual),
            "raw": ("pair", window, window),
            "rank": ("pair", rank, rank),
            "volscaled": ("pair", volscaled, volscaled),
            "ownlag": ("pair", ownlag, ownlag),
            "sector": ("pair", sector, sector),
            "volume": ("pair", volume_window, window),
            "range": ("pair", range_window, window),
            "overnight": ("pair", overnight_window, window),
            "downside": ("conditional", window, None),
            "tail": ("conditional", window, None),
        }

        for direction in DIRECTIONS:
            kind, leader_panel, follower_panel = directions[direction]
            if kind == "pair":
                lead, strength = lead_matrix_pair(leader_panel, follower_panel, LAG)
            else:
                lead, strength = lead_matrix_conditional(leader_panel, LAG, direction)
            A = gv.sparse_graph(lead, strength, None, top_k=TOP_K, margin=MARGIN, min_t=MIN_T)
            scores = graph_scores(A, names, logret, prices, p)
            for score_name in SCORES:
                score = scores[score_name]
                picks = score.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
                if len(picks) < 3:
                    continue
                forward = universe.reindex(picks).dropna()
                if len(forward) < 3:
                    continue
                records.append(_record(
                    p, date, f"{direction}__{score_name}", float(forward.mean()), ew_return, spy_return, regime
                ))

        rebound = bs.rebound_scores(logret.iloc[p - 251 : p + 1], prices, names, p)
        rebound_picks = rebound.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
        if len(rebound_picks) >= 3:
            records.append(_record(
                p, date, "rebound10", float(universe.reindex(rebound_picks).dropna().mean()),
                ew_return, spy_return, regime
            ))
        pool = [name for name in names if pd.notna(rebound.get(name))]
        random_picks = list(rng.choice(pool, size=min(TOP_N, len(pool)), replace=False)) if pool else []
        if len(random_picks) >= 3:
            records.append(_record(
                p, date, "random10", float(universe.reindex(random_picks).dropna().mean()),
                ew_return, spy_return, regime
            ))

    return records


def _timing_frame(prices: pd.DataFrame) -> pd.DataFrame:
    _, timing = ts._timing_frame()
    return timing.reindex(prices.index).ffill()


# ---------------------------------------------------------------------------
# Evaluation


def _paired(records: list[dict], a: str, b: str) -> dict:
    rows_a = {r["date"]: r for r in records if r["strategy"] == a}
    rows_b = {r["date"]: r for r in records if r["strategy"] == b}
    common = sorted(set(rows_a) & set(rows_b))
    values = np.array([rows_a[d]["excess_ew"] - rows_b[d]["excess_ew"] for d in common], dtype=float)
    rng = np.random.default_rng(SEED + 3)
    lo, hi = ngm._block_ci(values, rng) if len(values) else (np.nan, np.nan)
    return {
        "n": int(len(values)),
        "mean_pct": round(100 * float(values.mean()), 3) if len(values) else None,
        "ci95_pct": [round(100 * lo, 3), round(100 * hi, 3)],
    }


def evaluate(records: list[dict]) -> dict:
    off = [r for r in records if r["regime"] == "off"]
    summaries = {}
    for strategy in STRATEGIES + ("rebound10", "random10"):
        s = fs.summarize(off, strategy)
        s["minus_random"] = _paired(off, strategy, "random10") if strategy != "random10" else None
        summaries[strategy] = s
    selection = {}
    for strategy in STRATEGIES:
        s = summaries[strategy]
        dev = s["splits"].get("development") or {}
        val = s["splits"].get("validation") or {}
        hold = s["splits"].get("holdout") or {}
        selection[strategy] = {
            "dev_pct": dev.get("mean_net_excess_ew_pct"),
            "val_pct": val.get("mean_net_excess_ew_pct"),
            "hold_pct": hold.get("mean_net_excess_ew_pct"),
            "pooled_pct": s["pooled"].get("mean_net_excess_ew_pct"),
            "t": s["pooled"].get("t_nonoverlap"),
            "hit": dev.get("hit_rate"),
            "minus_random": s["minus_random"],
            "positive_dev_val": bool(
                dev.get("mean_net_excess_ew_pct", -9) > 0 and val.get("mean_net_excess_ew_pct", -9) > 0
            ),
            "positive_all_splits": bool(
                dev.get("mean_net_excess_ew_pct", -9) > 0
                and val.get("mean_net_excess_ew_pct", -9) > 0
                and hold.get("mean_net_excess_ew_pct", -9) > 0
            ),
        }
    ranked = sorted(selection.items(), key=lambda item: item[1].get("pooled_pct") or -99, reverse=True)
    return {"summaries": summaries, "selection": selection, "ranked": [name for name, _ in ranked]}


def markdown(payload: dict) -> str:
    selection = payload["results"]["selection"]
    summaries = payload["results"]["summaries"]
    ranked = payload["results"]["ranked"]
    lines = [
        "# Lead-lag re-search: leader/lagger definitions",
        "",
        f"Protocol `{PROTOCOL}` · generated {payload['generated_at']} · data through {payload['data_end']}.",
        "",
        "> **Superseded for leader/lagger selection.** This first pass did not "
        "jitter tied scores; its apparent `reverse_pagerank` result was a "
        "mega-cap/liquidity artifact. Use `lead_lag_redefine.md` and "
        "`lead_lag_peer_robust.md` for the corrected results.",
        "",
        "**Gap-filler regime only** (`raw_signal` false), top-10 long-only, 21-session "
        "hold, 20 bps round trip, excess over PIT equal-weight. Development + validation "
        "is the selection window; holdout is reported. Stage A fixes the graph at "
        f"{WINDOW} sessions, lag {LAG}, top-{TOP_K} edges, all connections.",
        "",
        "| Rank | Definition | Dev % | Val % | Hold % | Pooled % | t | vs random |",
        "|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for rank, name in enumerate(ranked[:40], start=1):
        row = selection[name]
        diff = row.get("minus_random") or {}
        lines.append(
            f"| {rank} | `{name}` | {_fmt(row['dev_pct'])} | {_fmt(row['val_pct'])} | "
            f"{_fmt(row['hold_pct'])} | {_fmt(row['pooled_pct'])} | {_fmt(row['t'])} | "
            f"{_fmt(diff.get('mean_pct'))} |"
        )

    positives = [name for name in ranked if selection[name]["positive_all_splits"]]
    devval = [name for name in ranked if selection[name]["positive_dev_val"]]
    lines.extend([
        "",
        "## Read",
        "",
        f"- Definitions positive in development and validation: "
        f"{', '.join(f'`{name}`' for name in devval[:15]) if devval else 'none'}.",
        f"- Definitions positive in all three splits: "
        f"{', '.join(f'`{name}`' for name in positives) if positives else 'none'}.",
        f"- Benchmarks: rebound {_fmt(summaries['rebound10']['pooled']['mean_net_excess_ew_pct'])}% "
        f"(t {_fmt(summaries['rebound10']['pooled']['t_nonoverlap'])}), "
        f"random {_fmt(summaries['random10']['pooled']['mean_net_excess_ew_pct'])}% "
        f"(t {_fmt(summaries['random10']['pooled']['t_nonoverlap'])}).",
        f"- Bonferroni threshold for {len(STRATEGIES)} two-sided tests: |t| ≈ {payload['bonferroni_t']:.2f}.",
        "",
        "The table is sorted by pooled selection performance. A positive cell is not "
        "a discovery; the holdout and the placebo/reversal checks decide whether it "
        "is worth a forward ledger.",
        "",
    ])
    return "\n".join(lines)


def _fmt(value) -> str:
    return "–" if value is None else f"{value:.3f}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-dates", type=int, default=None)
    parser.add_argument("--rebuild", action="store_true")
    args = parser.parse_args()

    if os.path.exists(CACHE_PATH) and args.max_dates is None and not args.rebuild:
        with open(CACHE_PATH, "rb") as handle:
            cached = pickle.load(handle)
        records = cached["records"]
    else:
        cross, _ = ts._timing_frame()
        data = load_market_data(include_outcomes=True)
        ohlcv = ngm.load_ohlcv(data["prices"])
        records = build_records(data, cross, ohlcv, max_dates=args.max_dates)
        if args.max_dates is None:
            with open(CACHE_PATH, "wb") as handle:
                pickle.dump({"records": records}, handle)

    results = evaluate(records)
    from scipy.stats import norm

    bonferroni_t = float(norm.ppf(1 - 0.05 / (2 * len(STRATEGIES))))
    payload = {
        "protocol": PROTOCOL,
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "data_end": max(row["date"] for row in records if row["strategy"] == "rebound10"),
        "rules": {
            "regime": "off-GSB only",
            "window": WINDOW, "lag": LAG, "top_k": TOP_K, "min_t": MIN_T,
            "top_n": TOP_N, "horizon": HORIZON, "cost": COST,
        },
        "directions": list(DIRECTIONS),
        "scores": list(SCORES),
        "bonferroni_t": round(bonferroni_t, 2),
        "results": results,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)
    with open(REPORT_MD, "w", encoding="utf-8") as handle:
        handle.write(markdown(payload))

    selection = results["selection"]
    ranked = results["ranked"]
    print(f"definitions={len(STRATEGIES)}  off-GSB dates={len({r['grid'] for r in records if r['regime']=='off'})}")
    print(f"{'rank':>4s} {'definition':34s} {'dev':>8s} {'val':>8s} {'hold':>8s} {'pooled':>8s} {'t':>6s}")
    for i, name in enumerate(ranked[:30], start=1):
        row = selection[name]
        print(f"{i:4d} {name:34s} {_fmt(row['dev_pct']):>8s} {_fmt(row['val_pct']):>8s} "
              f"{_fmt(row['hold_pct']):>8s} {_fmt(row['pooled_pct']):>8s} {_fmt(row['t']):>6s}")


if __name__ == "__main__":
    main()
