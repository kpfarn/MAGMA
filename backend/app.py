"""FastAPI demo: PageRank leaderboard + walk-forward baseline metrics.

Run from backend/:

    ../venv/bin/uvicorn app:app --reload

Then open http://127.0.0.1:8000/.
"""

import json
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import pandas as pd
import yfinance as yf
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
ANNUAL_FACTS = os.path.join(DATA, "external", "sec_annual_fundamentals_v1.json")
DASHBOARD = os.path.join(ROOT, "dashboard.html")
PORTFOLIO_PAGE = os.path.join(ROOT, "portfolio.html")
LEAD_LAG_PAGE = os.path.join(ROOT, "lead_lag.html")
FIGURES = os.path.join(ROOT, "..", "docs", "figures")
PORTFOLIO_ASSETS = os.path.join(ROOT, "assets")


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


LIVE_QUOTE_TTL_SECONDS = 120
_LIVE_CLOSES: dict[tuple, tuple[float, dict]] = {}


def live_closes(names: tuple) -> dict:
    """Recent Yahoo closes for portfolio quotes, cached briefly in-process.

    The packaged demo closes are a research snapshot and can be weeks old, so
    the portfolio views merge this short live tail over the cached history.
    Network failures fall back to the local cache instead of breaking quotes.
    """
    key = tuple(sorted(set(names)))
    cached = _LIVE_CLOSES.get(key)
    now = time.time()
    if cached and now - cached[0] < LIVE_QUOTE_TTL_SECONDS:
        return cached[1]
    try:
        data = yf.download(
            list(key),
            period="1mo",
            interval="1d",
            auto_adjust=True,
            progress=False,
            threads=False,
            group_by="column",
        )
    except Exception:
        return cached[1] if cached else {}

    if data is None or data.empty:
        return cached[1] if cached else {}
    if isinstance(data.columns, pd.MultiIndex):
        try:
            close = data.xs("Close", axis=1, level=0)
        except (KeyError, ValueError):
            return cached[1] if cached else {}
    elif "Close" in data:
        close = data[["Close"]].copy()
        close.columns = key[: len(close.columns)]
    else:
        return cached[1] if cached else {}

    result = {}
    for ticker in key:
        if ticker not in close.columns:
            continue
        series = pd.to_numeric(close[ticker], errors="coerce").dropna()
        if series.empty:
            continue
        index = pd.to_datetime(series.index)
        if getattr(index, "tz", None) is not None:
            index = index.tz_localize(None)
        series.index = index
        result[ticker] = series.loc[~series.index.duplicated(keep="last")].sort_index()
    if result:
        if len(_LIVE_CLOSES) > 64:
            _LIVE_CLOSES.clear()
        _LIVE_CLOSES[key] = (now, result)
        return result
    return cached[1] if cached else {}


def portfolio_series(ticker: str, live: dict) -> pd.Series:
    """Cached history with the newest live observations appended."""
    series = market_series(ticker)
    fresh = live.get(ticker)
    if fresh is None or fresh.empty:
        return series
    if series.empty:
        return fresh
    first = fresh.index[0]
    combined = pd.concat([series[series.index < first], fresh])
    return combined.loc[~combined.index.duplicated(keep="last")].sort_index()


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


@app.get("/portfolio/assets/{asset_name}", include_in_schema=False)
def portfolio_asset(asset_name: str):
    """Serve the small set of design assets used by the portfolio mockup."""
    allowed_assets = {
        "magma-emblem.png",
        "magma-wordmark.png",
        "portfolio-history.png",
        "stock-history.png",
        "query-history.png",
    }
    if asset_name not in allowed_assets:
        raise HTTPException(status_code=404, detail="Portfolio asset not found")
    path = os.path.join(PORTFOLIO_ASSETS, asset_name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Portfolio asset not found")
    return FileResponse(path, media_type="image/png")


@app.get("/portfolio", include_in_schema=False)
@app.get("/portfolio/profile", include_in_schema=False)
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
        "universe": "/api/market/universe",
        "profiles": "/api/market/profiles",
        "history": "/api/history",
        "sectors": "/api/sectors",
        "research": "/api/research/buy",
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
                    "/api/resilience", "/api/future-link", "/api/diffusion", "/api/delisting",
                    "/api/market-graph-buy", "/api/buy-screener", "/api/market/universe", "/api/market/quotes",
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
    live = live_closes(names)
    for ticker in names:
        series = portfolio_series(ticker, live)
        if series.empty:
            continue
        last = float(series.iloc[-1])
        recent_returns = series.pct_change().dropna().tail(30)
        year_prices = series.tail(252)
        realized_volatility = (
            float(recent_returns.std(ddof=1) * (252**0.5))
            if len(recent_returns) > 1 else None
        )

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
            "realized_vol_30d": round(realized_volatility, 4) if realized_volatility is not None else None,
            "high_52w": round(float(year_prices.max()), 4) if not year_prices.empty else None,
            "low_52w": round(float(year_prices.min()), 4) if not year_prices.empty else None,
            # Fundamentals aren't part of the cached market panel; keep this
            # explicit rather than implying a live or estimated P/E.
            "pe_ratio": None,
            "as_of": pd.Timestamp(series.index[-1]).date().isoformat(),
        })
    return {"as_of": quotes[0]["as_of"] if quotes else None, "quotes": quotes}


@app.get("/api/market/universe")
def api_market_universe() -> dict:
    """Tickers with cached prices, used to suggest valid portfolio holdings."""
    return {
        "tickers": sorted(known_tickers()),
        "demo_universe": list(DEMO_UNIVERSE),
    }


@lru_cache(maxsize=1)
def load_annual_fundamentals() -> dict:
    if not os.path.exists(ANNUAL_FACTS):
        return {}
    try:
        with open(ANNUAL_FACTS) as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}


PROFILE_TTL_SECONDS = 3600
_PROFILE_CACHE: dict[str, tuple[float, dict]] = {}


def _finite_number(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _latest_annual_net_income(ticker: str) -> float | None:
    records = load_annual_fundamentals().get("companies", {}).get(ticker, {}).get("records", [])
    if not records:
        return None
    record = max(records, key=lambda item: (item.get("filed", ""), item.get("end", "")))
    return _finite_number(record.get("net_income"))


def _profile_snapshot(ticker: str) -> dict:
    """Valuation and company metadata from Yahoo, cached in-process."""
    now = time.time()
    cached = _PROFILE_CACHE.get(ticker)
    if cached and now < cached[0]:
        return cached[1]

    try:
        info = yf.Ticker(ticker).info or {}
    except Exception:
        info = {}

    pe_ratio = _finite_number(info.get("trailingPE"))
    pe_source = "trailingPE" if pe_ratio is not None else None
    if pe_ratio is None:
        market_cap = _finite_number(info.get("marketCap"))
        net_income = _latest_annual_net_income(ticker)
        if market_cap and net_income and net_income > 0:
            pe_ratio = market_cap / net_income
            pe_source = "market_cap/net_income"

    def rounded(value, digits=4):
        number = _finite_number(value)
        return round(number, digits) if number is not None else None

    profile = {
        "ticker": ticker,
        "name": info.get("shortName") or info.get("longName"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "pe_ratio": rounded(pe_ratio),
        "pe_source": pe_source,
        "forward_pe": rounded(info.get("forwardPE")),
        "market_cap": rounded(info.get("marketCap"), 0),
        "shares_outstanding": rounded(info.get("sharesOutstanding"), 0),
        "trailing_eps": rounded(info.get("trailingEps")),
        "as_of": pd.Timestamp.now().date().isoformat(),
    }
    ttl = PROFILE_TTL_SECONDS if info else 300
    _PROFILE_CACHE[ticker] = (now + ttl, profile)
    return profile


@app.get("/api/market/profiles")
def api_market_profiles(tickers: str | None = None) -> dict:
    """Trailing P/E and company metadata for portfolio/watchlist views."""
    names = tuple(
        dict.fromkeys(
            normalize_symbol(name)
            for name in (tickers or ",".join(DEMO_UNIVERSE)).split(",")
            if name.strip()
        )
    )
    if not names:
        raise HTTPException(status_code=400, detail="provide at least one ticker")
    if len(names) > 100:
        raise HTTPException(status_code=400, detail="request at most 100 tickers")
    available = known_tickers()
    missing = [name for name in names if name not in available]
    if missing:
        raise HTTPException(status_code=404, detail=f"unknown cached tickers: {', '.join(missing)}")

    with ThreadPoolExecutor(max_workers=min(8, len(names))) as pool:
        profiles = list(pool.map(_profile_snapshot, names))
    return {"profiles": profiles}


@app.get("/api/market/fundamentals")
def api_market_fundamentals(ticker: str) -> dict:
    """Return the most recently filed annual fundamentals, if cached."""
    name = normalize_symbol(ticker)
    payload = load_annual_fundamentals()
    if not payload:
        return {"ticker": name, "available": False, "source": "SEC annual facts cache unavailable"}
    records = payload.get("companies", {}).get(name, {}).get("records", [])
    if not records:
        return {"ticker": name, "available": False, "source": "No annual facts for this ticker"}
    record = max(records, key=lambda item: (item.get("filed", ""), item.get("end", "")))
    return {
        "ticker": name,
        "available": True,
        "period_end": record.get("end"),
        "filed": record.get("filed"),
        "revenue": record.get("revenue"),
        "net_income": record.get("net_income"),
        "operating_income": record.get("operating_income"),
        "assets": record.get("assets"),
        "source": payload.get("source", "SEC CompanyFacts"),
    }


@app.get("/api/market/history")
def api_market_history(ticker: str, days: int = 126) -> dict:
    """Adjusted close history for a chart in the portfolio UI."""
    name = normalize_symbol(ticker)
    if days < 2 or days > 1260:
        raise HTTPException(status_code=400, detail="days must be between 2 and 1260")
    if name not in known_tickers():
        raise HTTPException(status_code=404, detail=f"no cached prices for {name}")
    series = portfolio_series(name, live_closes((name,))).tail(days)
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


def _optional_demo_json(name: str) -> dict:
    path = os.path.join(DEMO, name)
    if not os.path.exists(path):
        return {}
    try:
        with open(path) as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}


def _join_names(names: list[str]) -> str:
    values = [str(name) for name in names if name]
    if not values:
        return ""
    if len(values) == 1:
        return values[0]
    if len(values) == 2:
        return f"{values[0]} and {values[1]}"
    return ", ".join(values[:-1]) + f", and {values[-1]}"


def _fmt_pct(value, digits: int = 1) -> str:
    try:
        return f"{float(value) * 100:.{digits}f}%"
    except (TypeError, ValueError):
        return "—"


def _fmt_num(value, digits: int = 2) -> str:
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def _fmt_signed(value, digits: int = 3) -> str:
    try:
        return f"{float(value):+.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def _research_buy() -> dict:
    rec = _optional_demo_json("recommendations.json")
    ablation = _optional_demo_json("ablation.json")
    leaderboard = _optional_demo_json("leaderboard_2.5.json")
    sectors = _optional_demo_json("sectors100.json")
    if not rec and not ablation:
        raise HTTPException(
            status_code=503,
            detail="research assets missing; run `make recommend` and `make ablation`",
        )

    rec_all = rec.get("candidates") or []
    graph_all = (ablation.get("latest") or {}).get("candidates") or []
    rec_rank = {item.get("ticker"): item for item in rec_all if item.get("ticker")}
    graph_rank = {item.get("ticker"): item for item in graph_all if item.get("ticker")}
    top_rec = rec_all[:5]
    top_graph = graph_all[:5]
    rec_names = [item.get("ticker") for item in top_rec]
    graph_names = [item.get("ticker") for item in top_graph]
    overlap = [
        name for name in rec_names
        if name in graph_rank and int(graph_rank[name].get("rank", 999)) <= 5
    ]
    graph_additions = [name for name in graph_names if name not in rec_names]
    rec_only = [name for name in rec_names if name not in graph_names]

    candidates = []
    seen = set()
    rec_top_tickers = set(rec_names)
    additions = [item for item in top_graph if item.get("ticker") not in rec_names]
    for item in top_rec + additions:
        ticker = item.get("ticker")
        if not ticker or ticker in seen:
            continue
        seen.add(ticker)
        tags = []
        if ticker in rec_rank:
            rank_item = rec_rank[ticker]
            tags.append(f"LambdaRank #{rank_item.get('rank')} ({_fmt_signed(rank_item.get('score'))})")
        if ticker in graph_rank:
            rank_item = graph_rank[ticker]
            tags.append(f"Classic+graph #{rank_item.get('rank')} ({_fmt_signed(rank_item.get('score'))})")
        sector = sectors.get(ticker)
        if sector:
            tags.append(sector)
        score_item = rec_rank.get(ticker) if ticker in rec_top_tickers else graph_rank.get(ticker)
        candidates.append({
            "ticker": ticker,
            "score": (score_item or {}).get("score"),
            "tags": tags,
        })
        if len(candidates) >= 7:
            break

    as_of = rec.get("as_of") or ablation.get("as_of") or "the latest snapshot"
    rec_text = ", ".join(
        f"{item.get('ticker')} ({_fmt_signed(item.get('score'))})" for item in top_rec
    )
    graph_text = ", ".join(
        f"{item.get('ticker')} ({_fmt_signed(item.get('score'))})" for item in top_graph
    )
    summary_parts = []
    if rec_text:
        summary_parts.append(
            f"As of {as_of}, the LambdaRank walk-forward model ranks {rec_text}."
        )
    if graph_text:
        summary_parts.append(f"The classic+graph ablation's top five are {graph_text}.")
    if overlap:
        summary_parts.append(
            f"{_join_names(overlap)} appear in both top fives, giving them the strongest cross-model support."
        )
    if graph_additions:
        summary_parts.append(
            f"{_join_names(graph_additions)} are graph-model additions outside the LambdaRank top five."
        )

    notes = []
    if overlap:
        verb = "is" if len(overlap) == 1 else "are"
        noun = "name" if len(overlap) == 1 else "names"
        notes.append({
            "label": "Cross-model agreement",
            "text": f"{_join_names(overlap)} {verb} the only {noun} in both top fives. That agreement is the strongest buy signal in the snapshot.",
        })
    divergent = []
    if rec_only:
        divergent.append(f"LambdaRank favors {_join_names(rec_only)}")
    if graph_additions:
        divergent.append(f"the graph model favors {_join_names(graph_additions)}")
    if divergent:
        notes.append({
            "label": "Where the models diverge",
            "text": "; ".join(divergent) + ". Treat single-model names as lower-conviction ideas.",
        })

    lb_names = [item.get("ticker") for item in (leaderboard.get("scores") or [])[:5]]
    if lb_names:
        graph_overlap = [name for name in graph_names if name in lb_names]
        text = f"The PageRank lead-lag graph ranks {_join_names(lb_names)} highest."
        if graph_overlap:
            verb = "also appears" if len(graph_overlap) == 1 else "also appear"
            text += f" {_join_names(graph_overlap)} {verb} in the classic+graph top five, so the network context supports that part of the list."
        notes.append({"label": "Graph context", "text": text})

    backtest = rec.get("backtest") or {}
    strategy = backtest.get("strategy") or {}
    benchmark = backtest.get("benchmark") or {}
    if strategy and benchmark:
        text = (
            f"The model's own long-only backtest returned {_fmt_pct(strategy.get('ann'))} "
            f"annualized versus {_fmt_pct(benchmark.get('ann'))} for the equal-weight benchmark "
            f"(Sharpe {_fmt_num(strategy.get('sharpe'))} versus {_fmt_num(benchmark.get('sharpe'))}"
        )
        if backtest.get("excess_ann") is not None:
            text += f", excess {_fmt_pct(backtest.get('excess_ann'), 2)}/yr"
        if backtest.get("hit_rate") is not None:
            text += f", monthly hit rate {_fmt_pct(backtest.get('hit_rate'))}"
        text += ")."
        notes.append({"label": "Validation check", "text": text})

    if overlap:
        headline = f"Buy candidates: {_join_names(overlap)} lead the cross-model screen"
    elif rec_names:
        headline = f"Buy candidates: {_join_names(rec_names[:2])} lead the LambdaRank screen"
    else:
        headline = "Buy candidates from the latest model run"

    return {
        "topic": "buy",
        "as_of": as_of,
        "headline": headline,
        "summary": " ".join(summary_parts),
        "candidates": candidates,
        "notes": notes,
        "caveat": (
            "These are point-in-time research candidates, not investment advice. "
            "The recommendation model's long-only backtest has not cleared the equal-weight "
            "benchmark out of sample, so treat this as a watchlist and size positions accordingly."
        ),
        "sources": [
            "recommendations.json",
            "ablation.json",
            "leaderboard_2.5.json",
            "sectors100.json",
        ],
    }


def _research_sell(tickers: str | None = None) -> dict:
    resilience = _optional_demo_json("resilience.json")
    diffusion = _optional_demo_json("diffusion.json")
    recommendations = _optional_demo_json("recommendations.json")
    if not resilience and not diffusion:
        raise HTTPException(
            status_code=503,
            detail="risk assets missing; run `make resilience` and `make diffusion`",
        )

    requested = tuple(
        dict.fromkeys(
            normalize_symbol(name)
            for name in (tickers or "").split(",")
            if name.strip()
        )
    )
    as_of = resilience.get("as_of") or diffusion.get("as_of") or "the latest snapshot"
    if not requested:
        return {
            "topic": "sell",
            "as_of": as_of,
            "headline": "No portfolio holdings to evaluate",
            "summary": "Add at least one position to your portfolio before asking for a sell candidate.",
            "candidates": [],
            "notes": [],
            "caveat": "This is a research tool, not investment advice.",
            "sources": ["resilience.json", "diffusion.json"],
        }

    resilience_scores = {
        item.get("ticker"): item for item in (resilience.get("scores") or [])
        if item.get("ticker")
    }
    diffusion_scores = {
        item.get("ticker"): item for item in (diffusion.get("scores") or [])
        if item.get("ticker")
    }
    try:
        quote_payload = api_market_quotes(",".join(requested))
        quotes_by_ticker = {
            item.get("ticker"): item for item in (quote_payload.get("quotes") or [])
            if item.get("ticker")
        }
    except Exception:
        quotes_by_ticker = {}

    rows = []
    for ticker in requested:
        risk = resilience_scores.get(ticker)
        downside = diffusion_scores.get(ticker)
        quote = quotes_by_ticker.get(ticker)
        rows.append({
            "ticker": ticker,
            "risk": risk,
            "downside": downside,
            "quote": quote,
            "vol": (quote or {}).get("realized_vol_30d") or 0.0,
        })
    max_vol = max((row["vol"] for row in rows), default=0.0) or 1.0

    buy_top = [item.get("ticker") for item in (recommendations.get("candidates") or [])[:5]]
    for row in rows:
        risk = row["risk"] or {}
        downside = row["downside"] or {}
        quote = row["quote"] or {}
        vol_risk = row["vol"] / max_vol if max_vol else 0.0
        fragility = None
        if risk.get("fragile_rank") is not None:
            # fragile_rank 1 is the worst; 100 is the most resilient.
            fragility = max(0.0, min(1.0, (100 - float(risk["fragile_rank"])) / 99))
        low_confidence = None
        if downside.get("low_rank") is not None:
            # low_rank 1 is the least confident; 100 is the most confident.
            low_confidence = max(0.0, min(1.0, (100 - float(downside["low_rank"])) / 99))

        if low_confidence is not None:
            score = 0.70 * low_confidence + 0.20 * (fragility or 0.0) + 0.10 * vol_risk
        elif fragility is not None:
            score = 0.80 * fragility + 0.20 * vol_risk
        else:
            change_21d = quote.get("change_21d")
            downside_move = max(0.0, -(change_21d or 0.0)) / 0.20
            score = 0.50 * vol_risk + 0.50 * min(1.0, downside_move)
        row["score"] = score

    rows.sort(key=lambda row: row["score"], reverse=True)
    top_rows = rows[:5]

    candidates = []
    for row in top_rows:
        ticker = row["ticker"]
        risk = row["risk"] or {}
        downside = row["downside"] or {}
        quote = row["quote"] or {}
        tags = []
        if downside:
            tags.append(f"Diffusion low-rank #{downside.get('low_rank')}/100")
            tags.append(f"confidence {_fmt_num(downside.get('confidence'))}")
            tags.append(f"mean shock {_fmt_pct(downside.get('mean_return'), 2)}")
        if risk:
            tags.append(f"Fragility #{risk.get('fragile_rank')}/100")
            tags.append(f"beta {_fmt_signed(risk.get('beta'), 2)}")
            tags.append(f"shock exposure {_fmt_pct(risk.get('exposure'), 2)}")
        if quote:
            tags.append(f"30d vol {_fmt_pct(quote.get('realized_vol_30d'))}")
            tags.append(f"21d return {_fmt_pct(quote.get('change_21d'))}")
        candidates.append({"ticker": ticker, "tags": tags})

    pick_row = rows[0]
    pick_ticker = pick_row["ticker"]
    pick_risk = pick_row["risk"] or {}
    pick_downside = pick_row["downside"] or {}
    pick_quote = pick_row["quote"] or {}
    reason_parts = []
    if pick_downside:
        reason_parts.append(
            f"The diffusion model puts it on its low-confidence list at #{pick_downside.get('low_rank')} of 100, "
            f"with confidence {_fmt_num(pick_downside.get('confidence'))} and a mean shock return of "
            f"{_fmt_pct(pick_downside.get('mean_return'), 2)}."
        )
    if pick_risk:
        reason_parts.append(
            f"Resilience places it at fragility #{pick_risk.get('fragile_rank')} of 100 "
            f"(where #1 is the most fragile), with beta {_fmt_signed(pick_risk.get('beta'), 2)} and "
            f"shock exposure {_fmt_pct(pick_risk.get('exposure'), 2)}."
        )
    if pick_quote:
        reason_parts.append(
            f"Recent 30-day volatility is {_fmt_pct(pick_quote.get('realized_vol_30d'))} annualized "
            f"and the 21-day return is {_fmt_pct(pick_quote.get('change_21d'))}."
        )
    if pick_ticker in buy_top:
        reason_parts.append(
            "It also ranks in the buy screen's top five, so the return and risk models disagree. "
            "That makes this a risk-driven trim case rather than a clean negative call."
        )

    ranked_names = [row["ticker"] for row in rows]
    summary_parts = [
        f"I evaluated {len(requested)} portfolio holding{'s' if len(requested) != 1 else ''} "
        f"against the repo's resilience and diffusion models."
    ]
    if len(ranked_names) >= 2:
        summary_parts.append(
            f"{pick_ticker} ranks as the best sell candidate in your portfolio, followed by "
            f"{_join_names(ranked_names[1:3])}."
        )
    else:
        summary_parts.append(f"{pick_ticker} ranks as the best sell candidate in your portfolio.")
    summary_parts.append(
        "The ranking weights the diffusion downside head most heavily, then resilience fragility and recent volatility."
    )

    notes = []
    if len(candidates) >= 2:
        notes.append({
            "label": "Second choice",
            "text": f"{candidates[1]['ticker']} is the next-weakest holding in the portfolio. "
                    "Use it as a comparison point rather than a second automatic sell.",
        })
    notes.append({
        "label": "Portfolio ranking",
        "text": "Weakest to strongest: " + _join_names(ranked_names) + ".",
    })
    if pick_ticker in buy_top:
        notes.append({
            "label": "Signal conflict",
            "text": f"{pick_ticker} also appears in the buy screen's top five. The risk models are flagging downside exposure while the return model still likes it, so the sell case is not unanimous.",
        })
    requested_set = set(requested)
    unowned_fragile = [
        item.get("ticker") for item in (resilience.get("most_fragile") or [])
        if item.get("ticker") and item.get("ticker") not in requested_set
    ][:3]
    if unowned_fragile:
        notes.append({
            "label": "Portfolio scope",
            "text": f"The universe screen's most fragile names include {_join_names(unowned_fragile)}, "
                    "but they are excluded because you do not hold them. This pick is the weakest "
                    "name you actually own.",
        })
    notes.append({
        "label": "How to use this",
        "text": "Selling is not necessarily the best action. This is a risk-based trim candidate, not a forecast that the stock will fall.",
    })

    return {
        "topic": "sell",
        "as_of": as_of,
        "headline": f"Best sell candidate from your portfolio: {pick_ticker}",
        "pick": {
            "ticker": pick_ticker,
            "label": "Best sell candidate",
            "reason": " ".join(reason_parts),
        },
        "summary": " ".join(summary_parts),
        "candidates": candidates,
        "notes": notes,
        "caveat": (
            "Selling is not necessarily the best idea. This is a risk-based trim candidate, "
            "not a forecast that the stock will fall. Consider taxes, cost basis, your thesis, "
            "position size, and the rest of the portfolio before acting."
        ),
        "sources": [
            "resilience.json",
            "diffusion.json",
            "recommendations.json",
            "market quotes",
        ],
    }


def _research_market() -> dict:
    sectors = _optional_demo_json("sectors100.json")
    recommendations = _optional_demo_json("recommendations.json")
    try:
        closes = demo_closes()
    except Exception:
        closes = pd.DataFrame()
    if closes.empty or len(closes) < 22:
        raise HTTPException(
            status_code=503,
            detail="market history missing; run `make demo-assets`",
        )

    latest = closes.iloc[-1]
    ret21 = (latest / closes.iloc[-22] - 1).dropna()
    ret5 = (latest / closes.iloc[-6] - 1).dropna() if len(closes) >= 6 else pd.Series(dtype=float)
    if ret21.empty:
        raise HTTPException(status_code=503, detail="no usable market history for the universe")

    as_of = pd.Timestamp(closes.index[-1]).date().isoformat()
    universe = int(len(ret21))
    average_21d = float(ret21.mean())
    median_21d = float(ret21.median())
    breadth_21d = float((ret21 > 0).mean())
    average_5d = float(ret5.mean()) if not ret5.empty else None
    breadth_5d = float((ret5 > 0).mean()) if not ret5.empty else None

    sector_returns = {}
    for ticker, value in ret21.items():
        sector = sectors.get(ticker)
        if sector:
            sector_returns.setdefault(sector, []).append(float(value))
    sector_averages = {
        sector: sum(values) / len(values) for sector, values in sector_returns.items()
    }
    ranked_sectors = sorted(sector_averages.items(), key=lambda item: item[1], reverse=True)
    top_sectors = ranked_sectors[:3]
    bottom_sectors = sorted(sector_averages.items(), key=lambda item: item[1])[:3]

    leaders = ret21.sort_values(ascending=False).head(5)
    laggards = ret21.sort_values().head(5)
    candidates = []
    for ticker, value in leaders.items():
        tags = []
        sector = sectors.get(ticker)
        if sector:
            tags.append(sector)
        tags.append(f"21d {_fmt_pct(value)}")
        if not ret5.empty and ticker in ret5:
            tags.append(f"5d {_fmt_pct(ret5.get(ticker))}")
        candidates.append({"ticker": ticker, "tags": tags})

    summary_parts = [
        f"Across the {universe}-name universe as of {as_of}, {breadth_21d:.0%} of names are "
        f"above their 21-session-ago level, with a {average_21d:+.1%} average and "
        f"{median_21d:+.1%} median return."
    ]
    if average_5d is not None and breadth_5d is not None:
        summary_parts.append(
            f"Over the last five sessions, {breadth_5d:.0%} are positive and the average move is {average_5d:+.1%}."
        )
    if top_sectors and bottom_sectors:
        top_text = ", ".join(f"{name} ({_fmt_pct(value)})" for name, value in top_sectors)
        bottom_text = ", ".join(f"{name} ({_fmt_pct(value)})" for name, value in bottom_sectors)
        summary_parts.append(f"Leadership is in {top_text}; laggards are {bottom_text}.")

    breadth_label = (
        "positive breadth" if breadth_21d >= 0.5 and average_21d >= 0
        else "negative breadth" if breadth_21d < 0.5 and average_21d < 0
        else "mixed breadth"
    )
    headline = (
        f"Universe direction: {breadth_label}, {top_sectors[0][0]} leading"
        if top_sectors else f"Universe direction: {breadth_label}"
    )

    notes = [
        {
            "label": "Breadth",
            "text": f"{int(round(breadth_21d * universe))} of {universe} names are positive over 21 sessions. "
                    f"The median return ({_fmt_pct(median_21d)}) is above the average ({_fmt_pct(average_21d)}), "
                    "so a smaller group of large laggards is pulling the mean down.",
        },
        {
            "label": "Sector tape",
            "text": "Best: " + ", ".join(f"{name} {_fmt_pct(value)}" for name, value in top_sectors)
                    + ". Worst: " + ", ".join(f"{name} {_fmt_pct(value)}" for name, value in bottom_sectors) + ".",
        },
    ]
    if not ret5.empty:
        notes.append({
            "label": "Five-session tone",
            "text": f"{breadth_5d:.0%} of names are positive over the last five sessions, "
                    f"with an average move of {average_5d:+.1%}.",
        })
    buy_top = [item.get("ticker") for item in (recommendations.get("candidates") or [])[:5]]
    buy_laggards = [ticker for ticker in buy_top if ticker in laggards.index]
    if buy_laggards:
        notes.append({
            "label": "Model positioning",
            "text": f"The buy screen's top names include {_join_names(buy_laggards)}, which are among the "
                    "21-day laggards. The model is leaning against the current tape rather than chasing strength.",
        })

    return {
        "topic": "market",
        "as_of": as_of,
        "headline": headline,
        "summary": " ".join(summary_parts),
        "candidates": candidates,
        "notes": notes,
        "caveat": (
            "This is a cross-sectional snapshot of the packaged 100-name universe over 21 sessions, "
            "not a forecast. It describes what has happened, not what will happen next."
        ),
        "sources": ["closes100.csv", "sectors100.json", "recommendations.json"],
    }


@app.get("/api/research/{topic}")
def api_research(topic: str, tickers: str | None = None) -> dict:
    """Grounded research narrative built from the repo's model outputs."""
    topic = topic.lower()
    if topic == "buy":
        return _research_buy()
    if topic == "sell":
        return _research_sell(tickers)
    if topic == "market":
        return _research_market()
    raise HTTPException(status_code=404, detail="unknown research topic")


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
