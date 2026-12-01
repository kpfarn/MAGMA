"""FastAPI demo: PageRank leaderboard + walk-forward baseline metrics.

Run from backend/:

    ../venv/bin/uvicorn app:app --reload

Then open http://127.0.0.1:8000/.
"""

import json
import os
from functools import lru_cache

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
)

try:  # flat imports when run from inside backend/
    from config import TICKERS
    from formulas import log_returns, pagerank as pagerank_scores
    from pagerank import build_graph, load_returns
    from security_master import normalize_symbol
    from yfin import download_ticker
except ImportError:  # package import: python -m backend.app
    from .config import TICKERS
    from .formulas import log_returns, pagerank as pagerank_scores
    from .pagerank import build_graph, load_returns
    from .security_master import normalize_symbol
    from .yfin import download_ticker

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "..", "data")
RAW = os.path.join(DATA, "raw")
DEMO = os.path.join(DATA, "demo")
DEMO_CLOSES = os.path.join(DEMO, "closes100.csv")
DASHBOARD = os.path.join(ROOT, "dashboard.html")
PORTFOLIO_PAGE = os.path.join(ROOT, "portfolio.html")
LEAD_LAG_PAGE = os.path.join(ROOT, "lead_lag.html")
FIGURES = os.path.join(ROOT, "..", "docs", "figures")


def _demo_universe() -> tuple:
    """100-name packaged demo universe, falling back to the 10-name smoke set."""
    if os.path.exists(DEMO_CLOSES):
        try:
            columns = pd.read_csv(DEMO_CLOSES, nrows=0, index_col=0).columns.tolist()
            if len(columns) >= 3:
                return tuple(columns)
        except Exception:
            pass
    return tuple(TICKERS)


DEMO_UNIVERSE = _demo_universe()

app = FastAPI(title="Capstone Quant Demo", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # local demo only; tighten before deploying
    allow_methods=["*"],
    allow_headers=["*"],
)


def load(ticker: str) -> pd.DataFrame:
    path = os.path.join(RAW, f"{ticker}.csv")
    if os.path.exists(path):
        return pd.read_csv(path, index_col=0, skiprows=[1, 2], parse_dates=True)
    data = download_ticker(ticker)
    os.makedirs(RAW, exist_ok=True)
    data.to_csv(path)
    return data


@lru_cache(maxsize=1)
def known_tickers() -> frozenset:
    """Tickers available from the packaged demo file or the raw cache."""
    names = set()
    if os.path.exists(DEMO_CLOSES):
        try:
            names.update(pd.read_csv(DEMO_CLOSES, nrows=0, index_col=0).columns)
        except Exception:
            pass
    if os.path.isdir(RAW):
        names.update(f[:-4] for f in os.listdir(RAW) if f.endswith(".csv"))
    return frozenset(names)


def parse_tickers(tickers: str | None) -> tuple:
    names = [
        t.strip().upper()
        for t in (tickers or ",".join(DEMO_UNIVERSE)).split(",")
        if t.strip()
    ]
    if len(names) < 3:
        raise HTTPException(status_code=400, detail="need at least 3 tickers")
    known = known_tickers()
    missing = [t for t in names if t not in known]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"no cached prices for {', '.join(missing)}; run backend/prices.py first",
        )
    return tuple(names)


@lru_cache(maxsize=1)
def demo_closes() -> pd.DataFrame:
    return pd.read_csv(DEMO_CLOSES, index_col=0, parse_dates=True)


@lru_cache(maxsize=256)
def market_series(ticker: str) -> pd.Series:
    """Adjusted close series from the packaged panel or an existing raw cache."""
    if os.path.exists(DEMO_CLOSES):
        closes = demo_closes()
        if ticker in closes.columns:
            return closes[ticker].dropna()
    frame = load(ticker)
    if "Close" not in frame:
        return pd.Series(dtype=float)
    return pd.to_numeric(frame["Close"], errors="coerce").dropna()


def returns_for(names: tuple) -> pd.DataFrame:
    """Log returns, preferring the packaged 100-name demo close file."""
    if os.path.exists(DEMO_CLOSES):
        closes = demo_closes()
        if all(name in closes.columns for name in names):
            return pd.DataFrame(
                {name: log_returns(closes[name]) for name in names}
            ).dropna()
    return load_returns(list(names))


@lru_cache(maxsize=32)
def leaderboard(tickers: tuple, window: int, max_lag: int, top_k: int,
                margin: float, min_t: float) -> dict:
    """Rank a ticker list with the directed lead-lag PageRank graph.

    Cached because the graph only changes when prices are refreshed. The graph
    convention is A[follower, leader] = lead strength (docs/pagerank.md §6).
    """
    returns = returns_for(tickers)
    if returns.empty:
        raise HTTPException(status_code=400, detail="no overlapping return history")

    A, names = build_graph(
        returns,
        window=window,
        max_lag=max_lag,
        top_k=top_k,
        margin=margin,
        min_t=min_t,
    )
    raw = pagerank_scores(A)
    span = float(raw.max() - raw.min())
    normalized = (raw - raw.min()) / span if span > 0 else raw * 0

    lead = A.sum(axis=0)   # incoming weight: how much this name leads others
    follow = A.sum(axis=1)  # outgoing weight: how much this name follows others

    rows = []
    for i, ticker in enumerate(names):
        # PageRank flows from a follower row to a leader column, so the
        # rank contributors are the followers j with A[j, i] > 0.
        incoming = [
            (names[j], float(raw[j] * A[j, i]), float(A[j, i]))
            for j in range(len(names))
            if A[j, i] > 0
        ]
        incoming_total = sum(value for _, value, _ in incoming)
        incoming.sort(key=lambda item: item[1], reverse=True)
        contributors = [
            {
                "ticker": leader,
                "weight": round(weight, 4),
                "share": round(value / incoming_total, 4) if incoming_total else 0.0,
            }
            for leader, value, weight in incoming[:5]
        ]
        rows.append({
            "ticker": ticker,
            "score": round(float(normalized[i]), 4),
            "raw": round(float(raw[i]), 6),
            "lead_strength": round(float(lead[i]), 4),
            "follow_strength": round(float(follow[i]), 4),
            "leaders": [names[j] for j in range(len(names)) if A[i, j] > 0],
            "followers": [names[j] for j in range(len(names)) if A[j, i] > 0],
            "contributors": contributors,
        })
    rows.sort(key=lambda row: row["raw"], reverse=True)

    edges = [
        {
            "follower": names[i],
            "leader": names[j],
            "weight": round(float(A[i, j]), 4),
        }
        for i in range(len(names))
        for j in range(len(names))
        if A[i, j] > 0
    ]
    edges.sort(key=lambda edge: edge["weight"], reverse=True)

    return {
        "as_of": returns.index[-1].date().isoformat(),
        "start": returns.index[0].date().isoformat(),
        "window": window,
        "max_lag": max_lag,
        "min_t": min_t,
        "margin": margin,
        "top_k": top_k,
        "universe": list(names),
        "scores": rows,
        "edges": edges,
    }


@app.get("/", include_in_schema=False)
def dashboard():
    if not os.path.exists(DASHBOARD):
        raise HTTPException(status_code=500, detail="dashboard.html is missing")
    return FileResponse(DASHBOARD)


@app.get("/dashboard", include_in_schema=False)
@app.get("/leaderboard", include_in_schema=False)
def dashboard_alias():
    return RedirectResponse(url="/")


@app.get("/portfolio", include_in_schema=False)
@app.get("/portfolio/stock/{ticker}", include_in_schema=False)
def portfolio_page(ticker: str | None = None):
    """Figma-inspired portfolio UI; the original research dashboard stays at /."""
    if not os.path.exists(PORTFOLIO_PAGE):
        raise HTTPException(status_code=500, detail="portfolio.html is missing")
    return FileResponse(PORTFOLIO_PAGE)


@app.get("/lead-lag", include_in_schema=False)
def lead_lag_page():
    """Interactive downside lead-lag / peer-momentum explorer."""
    if not os.path.exists(LEAD_LAG_PAGE):
        raise HTTPException(status_code=500, detail="lead_lag.html is missing")
    return FileResponse(LEAD_LAG_PAGE)


@app.get("/api/lead-lag")
def api_lead_lag() -> dict:
    return _demo_json(
        "lead_lag_explorer.json",
        "lead_lag_explorer.json missing; run `make lead-lag-explorer`",
    )


@app.get("/api/peer-tertiary")
def api_peer_tertiary() -> dict:
    return _demo_json(
        "peer_tertiary.json",
        "peer_tertiary.json missing; run `make peer-tertiary`",
    )


@app.get("/api", include_in_schema=False)
def api_index() -> dict:
    return {
        "dashboard": "/",
        "lead_lag": "/lead-lag",
        "peer_tertiary": "/api/peer-tertiary",
        "docs": "/docs",
        "health": "/api/health",
        "leaderboard": "/api/leaderboard",
        "history": "/api/history",
        "sectors": "/api/sectors",
        "backtest": "/api/backtest",
        "recommendations": "/api/recommendations",
        "ablation": "/api/ablation",
        "resilience": "/api/resilience",
        "future_link": "/api/future-link",
        "diffusion": "/api/diffusion",
        "delisting": "/api/delisting",
        "market_graph_buy": "/api/market-graph-buy",
        "buy_screener": "/api/buy-screener",
        "forward_tracker": "/api/forward-tracker",
        "robustness_lab": "/api/robustness-lab",
        "method_menu": "/api/method-menu",
        "figures": "/figures/fig2_result.png",
        "architecture": "/api/architecture",
    }


ARCHITECTURE = {
    "pipeline": [
        {
            "name": "Data",
            "status": "done",
            "detail": "Point-in-time universe + yfinance cache",
        },
        {
            "name": "Graph",
            "status": "done",
            "detail": f"Directed lead-lag PageRank snapshot ({len(DEMO_UNIVERSE)} names)",
        },
        {
            "name": "Features",
            "status": "done",
            "detail": "Momentum, reversal, vol, RSI, beta",
        },
        {
            "name": "Ranker",
            "status": "done",
            "detail": "LambdaRank walk-forward floor",
        },
        {
            "name": "Backtest",
            "status": "done",
            "detail": "Costs, benchmarks, average and worst-offset drawdown",
        },
    ],
    "heads": [
        {
            "name": "Causal resilience",
            "status": "beta",
            "detail": "Market-shock seed → reverse lead-lag PageRank (graph proxy)",
        },
        {
            "name": "Future link",
            "status": "beta",
            "detail": "Retention + formation link models → predicted graph → Δ PageRank",
        },
        {
            "name": "Diffusion",
            "status": "beta",
            "detail": "20 shock scenarios → directed cascade → return distribution → confidence",
        },
    ],
    "sources": [
        {"name": "yfinance OHLCV", "status": "done"},
        {"name": "point-in-time S&P 500", "status": "done"},
        {"name": "10-K / transcripts", "status": "planned"},
    ],
    "next": [
        "Total-loss-on-death overlay is live (see data/demo/delisting.md); 223 unpriceable exits charged, strategy drag is an upper bound",
        "Diffusion beta is live (see data/demo/diffusion.md); 20 shock scenarios → directed cascade → confidence score",
        "Future-link beta is live (see data/demo/future_link.md); "
        "formation beats Adamic-Adar, retention does not beat current edge weight yet",
        "Causal-resilience beta is live (see data/demo/resilience.md); validate it on a PIT panel",
        "First 100-name graph ablation done (see data/demo/ablation.md)",
        "Cross-asset graph buy signal is live (see data/demo/market_graph_buy.md); retrospective 252d hit rate 100%, forward ledger open",
        "Timed buy screener is live (see data/demo/buy_screener.md); GSB-2 timing + balanced/barbell/risk-on baskets, forward ledger open",
        "Scale to a point-in-time 592-name panel or PIT top-100 per rebalance",
        "Paper-trade a candidate list before calling it a recommendation",
    ],
}


@app.get("/api/architecture")
def api_architecture() -> dict:
    """What is built, what is next, and where the three heads fit."""
    return ARCHITECTURE


@app.exception_handler(404)
async def not_found(request: Request, _exc):
    """Point wrong URLs at the demo instead of a bare FastAPI 404."""
    path = request.url.path
    if path.startswith(("/api/", "/pagerank")):
        return JSONResponse(
            status_code=404,
            content={
                "detail": "Not Found",
                "endpoints": [
                    "/", "/api/health", "/api/leaderboard", "/api/backtest",
                    "/api/resilience", "/api/future-link", "/api/diffusion",
                    "/api/delisting", "/api/market-graph-buy", "/api/buy-screener",
                    "/api/architecture", "/docs",
                ],
            },
        )
    return HTMLResponse(
        status_code=404,
        content="""<!doctype html>
<title>404 - demo</title>
<body style="font-family:system-ui;background:#0b0f14;color:#e6edf3;padding:40px">
<h1>404</h1>
<p>That path is not part of the demo.</p>
<p>Try <a style="color:#5eead4" href="/">the dashboard</a>,
<a style="color:#5eead4" href="/docs">API docs</a>, or
<a style="color:#5eead4" href="/api/health">health</a>.</p>
</body>""",
    )


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "cached_tickers": len([f for f in os.listdir(RAW) if f.endswith(".csv")])
        if os.path.isdir(RAW) else 0,
        "demo_universe": len(DEMO_UNIVERSE),
        "demo_closes": os.path.exists(DEMO_CLOSES),
        "panel": os.path.exists(os.path.join(DATA, "panel", "closes.csv")),
        "backtest": os.path.exists(os.path.join(DEMO, "backtest.json")),
        "ablation": os.path.exists(os.path.join(DEMO, "ablation.json")),
        "resilience": os.path.exists(os.path.join(DEMO, "resilience.json")),
        "future_link": os.path.exists(os.path.join(DEMO, "future_link.json")),
        "diffusion": os.path.exists(os.path.join(DEMO, "diffusion.json")),
        "delisting": os.path.exists(os.path.join(DEMO, "delisting.json")),
        "lead_lag_explorer": os.path.exists(os.path.join(DEMO, "lead_lag_explorer.json")),
        "peer_tertiary": os.path.exists(os.path.join(DEMO, "peer_tertiary.json")),
    }


@app.get("/health", include_in_schema=False)
def health_alias() -> dict:
    return health()


@app.get("/api/leaderboard")
def api_leaderboard(
    tickers: str | None = None,
    window: int = 126,
    max_lag: int = 3,
    top_k: int = 3,
    margin: float = 0.05,
    min_t: float = 2.5,
) -> dict:
    # Default demo requests can be served from the precomputed assets, so a
    # fresh server does not rebuild the graph on first load.
    if tickers is None and (window, max_lag, top_k, margin) == (126, 3, 3, 0.05):
        path = os.path.join(DEMO, f"leaderboard_{min_t:g}.json")
        if os.path.exists(path):
            with open(path) as handle:
                return json.load(handle)
    names = parse_tickers(tickers)
    if window < 20:
        raise HTTPException(status_code=400, detail="window must be at least 20 days")
    if max_lag < 1:
        raise HTTPException(status_code=400, detail="max_lag must be at least 1")
    return leaderboard(names, window, max_lag, top_k, margin, min_t)


@app.get("/api/market/quotes")
def api_market_quotes(tickers: str | None = None) -> dict:
    """Cached adjusted-price snapshots for portfolio/watchlist views."""
    names = tuple(
        normalize_symbol(name)
        for name in (tickers or ",".join(DEMO_UNIVERSE)).split(",")
        if name.strip()
    )
    if not names:
        raise HTTPException(status_code=400, detail="provide at least one ticker")
    if len(names) > 100:
        raise HTTPException(status_code=400, detail="request at most 100 tickers")
    available = known_tickers()
    missing = [name for name in names if name not in available]
    if missing:
        raise HTTPException(status_code=404, detail=f"unknown cached tickers: {', '.join(missing)}")

    quotes = []
    for ticker in names:
        series = market_series(ticker)
        if series.empty:
            continue
        last = float(series.iloc[-1])

        def change(lookback: int) -> float | None:
            if len(series) <= lookback:
                return None
            base = float(series.iloc[-lookback - 1])
            return last / base - 1 if base else None

        quotes.append({
            "ticker": ticker,
            "close": round(last, 4),
            "change_1d": change(1),
            "change_5d": change(5),
            "change_21d": change(21),
            "as_of": pd.Timestamp(series.index[-1]).date().isoformat(),
        })
    return {"as_of": quotes[0]["as_of"] if quotes else None, "quotes": quotes}


@app.get("/api/market/history")
def api_market_history(ticker: str, days: int = 126) -> dict:
    """Adjusted close history for a chart in the portfolio UI."""
    name = normalize_symbol(ticker)
    if days < 2 or days > 1260:
        raise HTTPException(status_code=400, detail="days must be between 2 and 1260")
    if name not in known_tickers():
        raise HTTPException(status_code=404, detail=f"no cached prices for {name}")
    series = market_series(name).tail(days)
    if series.empty:
        raise HTTPException(status_code=404, detail=f"no usable price history for {name}")
    return {
        "ticker": name,
        "as_of": pd.Timestamp(series.index[-1]).date().isoformat(),
        "prices": [
            {"date": pd.Timestamp(date).date().isoformat(), "close": round(float(value), 4)}
            for date, value in series.items()
        ],
    }


# alias used by docs/pagerank.md
@app.get("/pagerank")
def api_pagerank(
    tickers: str | None = None,
    window: int = 126,
    max_lag: int = 3,
    top_k: int = 3,
    margin: float = 0.05,
    min_t: float = 2.5,
) -> dict:
    return api_leaderboard(tickers, window, max_lag, top_k, margin, min_t)


@app.get("/api/backtest")
def api_backtest() -> dict:
    path = os.path.join(DEMO, "backtest.json")
    if not os.path.exists(path):
        raise HTTPException(
            status_code=503,
            detail="backtest.json missing; run `python build_demo.py` from backend/",
        )
    with open(path) as handle:
        return json.load(handle)


def _demo_json(name: str, detail: str) -> dict:
    path = os.path.join(DEMO, name)
    if not os.path.exists(path):
        raise HTTPException(status_code=503, detail=detail)
    with open(path) as handle:
        return json.load(handle)


@app.get("/api/recommendations")
def api_recommendations() -> dict:
    return _demo_json(
        "recommendations.json",
        "recommendations.json missing; run `make recommend`",
    )


@app.get("/api/ablation")
def api_ablation() -> dict:
    return _demo_json(
        "ablation.json",
        "ablation.json missing; run `make ablation`",
    )


@app.get("/api/resilience")
def api_resilience() -> dict:
    return _demo_json(
        "resilience.json",
        "resilience.json missing; run `make resilience`",
    )


@app.get("/api/future-link")
def api_future_link() -> dict:
    return _demo_json(
        "future_link.json",
        "future_link.json missing; run `make future-link`",
    )


@app.get("/api/diffusion")
def api_diffusion() -> dict:
    return _demo_json(
        "diffusion.json",
        "diffusion.json missing; run `make diffusion`",
    )


@app.get("/api/delisting")
def api_delisting() -> dict:
    return _demo_json(
        "delisting.json",
        "delisting.json missing; run `make delisting`",
    )


@app.get("/api/market-graph-buy")
def api_market_graph_buy() -> dict:
    return _demo_json(
        "market_graph_buy.json",
        "market_graph_buy.json missing; run `make graph-buy`",
    )


@app.get("/api/buy-screener")
def api_buy_screener() -> dict:
    return _demo_json(
        "buy_screener.json",
        "buy_screener.json missing; run `make buy-screener`",
    )


@app.get("/api/forward-tracker")
def api_forward_tracker() -> dict:
    return _demo_json(
        "forward_tracker.json",
        "forward_tracker.json missing; run `make forward-tracker`",
    )


@app.get("/api/robustness-lab")
def api_robustness_lab() -> dict:
    return _demo_json(
        "robustness_lab.json",
        "robustness_lab.json missing; run `make robustness-lab`",
    )


@app.get("/api/method-menu")
def api_method_menu() -> dict:
    return _demo_json(
        "method_menu.json",
        "method_menu.json missing; run `make method-menu`",
    )


@app.get("/figures/{name}")
def figure_file(name: str):
    safe = os.path.basename(name)
    if safe != name or not safe.lower().endswith(".png"):
        raise HTTPException(status_code=404, detail="figure not found")
    path = os.path.join(FIGURES, safe)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="figure not found")
    return FileResponse(path)


@app.get("/api/history")
def api_history(min_t: float = 1.5) -> dict:
    return _demo_json(
        f"pagerank_history_{min_t:g}.json",
        "history missing; run `make demo-assets`",
    )


@app.get("/api/sectors")
def api_sectors() -> dict:
    return _demo_json(
        "sectors100.json",
        "sectors100.json missing; run `make demo-assets`",
    )


@app.get("/analyze")
def analyze(tickers: str = ",".join(TICKERS)) -> dict:
    out = {}
    for ticker in tickers.split(","):
        ticker = ticker.strip().upper()
        data = load(ticker)
        out[ticker] = {
            "rows": len(data),
            "last_date": str(data.index[-1].date()),
            "last_close": round(float(data["Close"].iloc[-1]), 2),
        }
    return out
