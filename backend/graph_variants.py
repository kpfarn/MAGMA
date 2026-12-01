"""Lead-lag graph variants with changed connections (protocol ``graph-variants-v1``).

The stock lead-lag graph in :mod:`pagerank` links every pair of names whose
lagged residual correlation is significant.  The earlier screeners used its
PageRank as a rank, which carried little signal at the rebound events.  This
module changes two things:

1. **Connections.**  Edges are restricted to cross-sector pairs, to
   within-sector pairs, or left unrestricted.  Sector labels are the trailing
   market-adjusted correlation with the nine sector ETFs, so they are
   point-in-time.
2. **Use of the graph.**  Besides PageRank, a *catch-up* score is computed:
   the leader-weighted 5-session return of each name's leaders minus the
   name's own 5-session return.  A positive gap means the leaders have moved
   and the follower has not yet, so it is a candidate to buy.  This differs from
   the earlier leader-rebound propagation, which weighted leader returns into a
   reversal score and did not work.

Controls: a sign-flipped catch-up (bottom-10 gap), a gated catch-up, and the
random-10 placebo.  All variants use the same weekly grid, 21-session holds,
20 bps round-trip costs and project splits as :mod:`frequent_signal`.

Selection discipline: the number of variants is fixed in ``VARIANTS`` below
(``SEARCH_COUNT`` is reported with the results).  Development and validation
are the selection window; the holdout has already been inspected in earlier
protocols and is reported, not used to choose.

Run from backend/:

    ../venv/bin/python graph_variants.py
"""

from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

try:
    import buy_screener as bs
    import frequent_signal as fs
    import timed_stock_signal as ts
    from formulas import pagerank
    from head_pit_eval import forward_targets, load_dollar_volume
    from panel import load_market_data
except ImportError:
    from . import buy_screener as bs
    from . import frequent_signal as fs
    from . import timed_stock_signal as ts
    from .formulas import pagerank
    from .head_pit_eval import forward_targets, load_dollar_volume
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "graph_variants.json")

PROTOCOL = "graph-variants-v1"
SECTORS = ("XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU")
SECTOR_WINDOW = 252
STEP = fs.STEP
HORIZON = fs.HORIZON
TOP_N = fs.TOP_N
ROUND_TRIP_COST = fs.ROUND_TRIP_COST
SEED = 20260524

# (score, connections, graph window, max lag)
VARIANTS = {
    "pr_base": ("pagerank", "all", 126, 3),
    "pr_cross": ("pagerank", "cross", 126, 3),
    "pr_within": ("pagerank", "within", 126, 3),
    "catch_base": ("catchup", "all", 126, 3),
    "catch_cross": ("catchup", "cross", 126, 3),
    "catch_within": ("catchup", "within", 126, 3),
    "catch_cross_short": ("catchup", "cross", 63, 5),
}
CONTROLS = ("catch_base_reversed", "catch_cross_gated", "random10")
STRATEGIES = tuple(VARIANTS) + CONTROLS
SEARCH_COUNT = len(STRATEGIES)


def sector_labels(p: int, names: list[str], logret: pd.DataFrame, cross_logret: pd.DataFrame) -> pd.Series:
    """Point-in-time sector label: strongest market-adjusted correlation."""
    lo = p - SECTOR_WINDOW + 1
    spy = cross_logret["SPY"].iloc[lo : p + 1]
    stocks = logret[names].iloc[lo : p + 1].sub(spy, axis=0)
    sectors = cross_logret[list(SECTORS)].iloc[lo : p + 1].sub(spy, axis=0)
    corr = pd.concat([stocks, sectors], axis=1).corr().loc[names, list(SECTORS)]
    return corr.idxmax(axis=1)


def lead_matrix(window_returns: pd.DataFrame, max_lag: int) -> tuple[np.ndarray, np.ndarray]:
    """Lead correlation and t-strength, as in :func:`pagerank.build_graph`."""
    R = window_returns.dropna()
    market = R.mean(axis=1)
    beta = R.apply(lambda s: s.cov(market) / market.var())
    R = R - np.outer(market.values, beta.values)
    X = R.values.astype(float)
    n = X.shape[1]
    lead = np.zeros((n, n))
    strength = np.zeros((n, n))
    for k in range(1, max_lag + 1):
        if k > len(X) - 2:
            break
        a, b = X[:-k], X[k:]
        length = len(a)
        a_c = a - a.mean(axis=0)
        b_c = b - b.mean(axis=0)
        denominator = np.outer(a_c.std(axis=0, ddof=1), b_c.std(axis=0, ddof=1)) * (length - 1)
        corr = np.zeros((n, n))
        np.divide(a_c.T @ b_c, denominator, out=corr, where=denominator != 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            t_stat = corr * np.sqrt((length - 2) / (1 - corr ** 2))
        t_stat = np.nan_to_num(t_stat, nan=0.0, posinf=np.inf, neginf=0.0)
        better = t_stat > strength
        strength[better] = t_stat[better]
        lead[better] = corr[better]
    return lead, strength


def sparse_graph(lead: np.ndarray, strength: np.ndarray, mask: np.ndarray | None, top_k: int = 3,
                 margin: float = 0.05, min_t: float = 2.5) -> np.ndarray:
    """Follower x leader adjacency, optionally restricted to allowed pairs."""
    n = lead.shape[0]
    keep = (strength > min_t) & (lead > lead.T + margin)
    np.fill_diagonal(keep, False)
    if mask is not None:
        keep &= mask
    A = np.zeros((n, n))
    A.T[keep] = lead[keep]
    for row in A:
        nonzero = np.flatnonzero(row)
        if len(nonzero) > top_k:
            row[nonzero[np.argsort(row[nonzero])[:-top_k]]] = 0
    return A


def _connection_mask(labels: pd.Series, connections: str) -> np.ndarray | None:
    values = labels.to_numpy(dtype=object)
    same = values[:, None] == values[None, :]
    if connections == "cross":
        return ~same
    if connections == "within":
        return same
    return None


def _top(scores: pd.Series, n: int = TOP_N) -> list[str]:
    return scores.dropna().sort_values(ascending=False, kind="stable").head(n).index.tolist()


def _catchup(A: np.ndarray, names: list[str], logret: pd.DataFrame, p: int) -> pd.Series:
    """Leader-weighted 5-session return minus own 5-session return, demeaned."""
    r5 = logret[names].iloc[p - 4 : p + 1].sum()
    r5 = r5 - r5.mean()
    weight = A.sum(axis=1)
    leader = (A @ r5.values) / np.where(weight > 0, weight, np.nan)
    return pd.Series(leader - r5.values, index=names)


def variant_picks(
    p: int,
    names: list[str],
    logret: pd.DataFrame,
    cross_logret: pd.DataFrame,
    prices: pd.DataFrame,
    timing: pd.DataFrame,
    rng: np.random.Generator,
    cache: dict,
) -> dict[str, tuple[list[str], float]]:
    if "labels" not in cache:
        cache["labels"] = sector_labels(p, names, logret, cross_logret)
    labels = cache["labels"]

    graphs: dict[tuple[int, int, str], np.ndarray] = {}
    catch: dict[str, pd.Series] = {}
    pr: dict[str, pd.Series] = {}
    for key, (score, connections, window, lag) in VARIANTS.items():
        lead_key = (window, lag)
        if ("lead", lead_key) not in cache:
            window_returns = logret[names].iloc[p - window + 1 : p + 1]
            cache[("lead", lead_key)] = lead_matrix(window_returns, lag)
        lead, strength = cache[("lead", lead_key)]
        mask = _connection_mask(labels, connections)
        A = sparse_graph(lead, strength, mask)
        if score == "pagerank":
            pr[key] = pd.Series(pagerank(A), index=names)
        else:
            catch[key] = _catchup(A, names, logret, p)

    prices_now = prices.iloc[p][names]
    above20 = prices_now > prices.iloc[p - 19 : p + 1][names].mean()

    date = prices.index[p]
    state = timing.loc[date]
    absorption = float(state["absorption_pct"]) if pd.notna(state["absorption_pct"]) else np.nan
    stress_gate = bool(np.isfinite(absorption) and absorption >= 0.5)

    out: dict[str, tuple[list[str], float]] = {}
    for key, (score, connections, window, lag) in VARIANTS.items():
        if score == "pagerank":
            out[key] = (_top(pr[key]), 1.0)
        else:
            out[key] = (_top(catch[key].where(above20)), 1.0)
    base_catch = catch["catch_base"].where(above20).dropna()
    out["catch_base_reversed"] = (base_catch.sort_values(kind="stable").head(TOP_N).index.tolist(), 1.0)
    cross_catch = catch["catch_cross"].where(above20)
    out["catch_cross_gated"] = (_top(cross_catch) if stress_gate else [], 1.0 if stress_gate else 0.0)
    pool = [name for name in names if pd.notna(cross_catch.get(name))]
    picks = list(rng.choice(pool, size=min(TOP_N, len(pool)), replace=False)) if pool else []
    out["random10"] = ([str(x) for x in picks], 1.0)
    return out


def build_records(data: dict, cross: pd.DataFrame, timing: pd.DataFrame) -> tuple[list[dict], dict]:
    prices, members = data["prices"], data["members"]
    total_returns = data["total_loss_returns"]
    logret = np.log(prices.where(prices > 0)).diff()
    cross_logret = np.log(cross.reindex(prices.index)).diff()
    dollar_volume = load_dollar_volume(prices)
    timing = timing.reindex(prices.index)
    rng = np.random.default_rng(SEED)

    start_pos = max(bs.BETA_WINDOW, int(prices.index.searchsorted(pd.Timestamp(fs.START))))
    records: list[dict] = []
    for p in range(start_pos, len(prices.index), STEP):
        names = fs._universe(p, prices, members, logret, dollar_volume)
        if names is None:
            continue
        cache: dict = {}
        picks = variant_picks(p, names, logret, cross_logret, prices, timing, rng, cache)
        targets = forward_targets(total_returns, names, p, HORIZON)
        date = prices.index[p]
        spy_return = ts._spy_return(cross, date, HORIZON)
        if targets is None or spy_return is None:
            continue
        universe = pd.Series(targets["return"], index=names)
        ew_return = float(universe.mean())
        for strategy, (chosen, fraction) in picks.items():
            if not chosen or fraction <= 0:
                continue
            forward = universe.reindex(chosen).dropna()
            if forward.empty:
                continue
            basket_return = float(forward.mean())
            records.append({
                "grid": p,
                "date": str(date.date()),
                "strategy": strategy,
                "fraction": fraction,
                "basket_return": basket_return,
                "ew_return": ew_return,
                "spy_return": float(spy_return),
                "excess_ew": fraction * (basket_return - ew_return) - fraction * ROUND_TRIP_COST,
                "gross_excess_ew": fraction * (basket_return - ew_return),
                "hit": float(basket_return > ew_return),
            })

    last_p = len(prices.index) - 1
    names = fs._universe(last_p, prices, members, logret, dollar_volume)
    current: dict = {}
    if names is not None:
        now = variant_picks(last_p, names, logret, cross_logret, prices, timing, rng, {})
        current = {
            strategy: {"date": str(prices.index[last_p].date()), "picks": chosen, "fraction": fraction}
            for strategy, (chosen, fraction) in now.items()
        }
    return records, current


def main() -> None:
    cross, timing = ts._timing_frame()
    data = load_market_data(include_outcomes=True)
    records, current = build_records(data, cross, timing)
    summaries = {strategy: fs.summarize(records, strategy) for strategy in STRATEGIES}
    checks = {strategy: fs.promotion_check(summaries[strategy]) for strategy in STRATEGIES}

    payload = {
        "protocol": PROTOCOL,
        "search_count": SEARCH_COUNT,
        "step_sessions": STEP,
        "horizon_sessions": HORIZON,
        "top_n": TOP_N,
        "round_trip_cost": ROUND_TRIP_COST,
        "variants": {key: dict(zip(("score", "connections", "window", "max_lag"), value)) for key, value in VARIANTS.items()},
        "summaries": summaries,
        "promotion": checks,
        "current": current,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)

    print(f"searches={SEARCH_COUNT}")
    print(f"{'strategy':22s} {'ent/yr':>7s} {'dev':>8s} {'val':>8s} {'hold':>8s} {'pooled t':>9s} {'hit':>6s} promote")
    for strategy in STRATEGIES:
        s = summaries[strategy]
        block = s["splits"]
        vals = [block[name]["mean_net_excess_ew_pct"] if block[name] else float("nan") for name in ("development", "validation", "holdout")]
        hit = np.mean([r["hit"] for r in records if r["strategy"] == strategy]) if any(r["strategy"] == strategy for r in records) else float("nan")
        print(f"{strategy:22s} {s['pooled']['entries_per_year']:7.1f} {vals[0]:8.3f} {vals[1]:8.3f} {vals[2]:8.3f} {s['pooled']['t_nonoverlap']!s:>9s} {hit:6.2f} {checks[strategy]['promote']}")
    print("\ncurrent:")
    for strategy, block in current.items():
        print(f"  {strategy:22s} {block['date']} frac={block['fraction']:.2f} {block['picks']}")


if __name__ == "__main__":
    main()
