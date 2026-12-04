"""FastAPI demo: PageRank leaderboard + walk-forward baseline metrics.

Run from backend/:

    ../venv/bin/uvicorn app:app --reload

Then open http://127.0.0.1:8000/.
"""

import json
import math
import os
import time
import urllib.error
import urllib.request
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


def _load_local_env() -> None:
    """Load local .env values for the demo server without overriding real env."""
    root = os.path.dirname(ROOT)
    for name in (".env.local", ".env"):
        path = os.path.join(root, name)
        if not os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8") as handle:
                for line in handle:
                    stripped = line.strip()
                    if not stripped or stripped.startswith("#") or "=" not in stripped:
                        continue
                    key, value = stripped.split("=", 1)
                    value = value.strip().strip('"').strip("'")
                    if not value or value.lower() in {"placeholder", "changeme", "your-key-here"} or set(value) == {"*"}:
                        continue
                    os.environ.setdefault(key.strip(), value)
        except OSError:
            continue


_load_local_env()
DATA = os.path.join(ROOT, "..", "data")
RAW = os.path.join(DATA, "raw")
DEMO = os.path.join(DATA, "demo")
DEMO_CLOSES = os.path.join(DEMO, "closes100.csv")
ANNUAL_FACTS = os.path.join(DATA, "external", "sec_annual_fundamentals_v1.json")
SP500_NAMES = os.path.join(DEMO, "sp500_names.json")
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


@lru_cache(maxsize=1)
def sp500_names() -> dict:
    """Market display names for the current S&P 500 universe."""
    if not os.path.exists(SP500_NAMES):
        return {}
    try:
        with open(SP500_NAMES, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}
    return {str(ticker): str(name) for ticker, name in data.items() if name}


@lru_cache(maxsize=1)
def sp500_universe() -> tuple[tuple[str, ...], str | None]:
    """Current S&P 500 members that have cached price data.

    The membership panel is point-in-time and regenerated by ``make panel``.
    A fresh checkout without it falls back to the packaged demo universe.
    """
    path = os.path.join(DATA, "panel", "membership_all.csv")
    if not os.path.exists(path):
        return (), None
    try:
        frame = pd.read_csv(path, index_col=0, parse_dates=True)
    except (OSError, ValueError):
        return (), None
    if frame.empty:
        return (), None
    latest = frame.iloc[-1]
    known = known_tickers()
    names = sorted({
        str(ticker)
        for ticker, member in latest.items()
        if bool(member) and str(ticker) in known
    })
    return tuple(names), str(pd.Timestamp(frame.index[-1]).date())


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
        "portfolio": "/portfolio",
        "lead_lag": "/lead-lag",
        "peer_tertiary": "/api/peer-tertiary",
        "docs": "/docs",
        "health": "/api/health",
        "leaderboard": "/api/leaderboard",
        "universe": "/api/market/universe",
        "profiles": "/api/market/profiles",
        "history": "/api/history",
        "intraday": "/api/market/intraday?ticker=AAPL&interval=1m",
        "validate_trade": "/api/market/validate-trade?ticker=AAPL&date=2026-12-02&price=350",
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
        "method_current": "/api/method-current",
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
        "Validate the causal-resilience head on a point-in-time panel",
        "Settle the GSB-2 and momentum/peer forward ledgers before promoting either method",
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
                    "/", "/portfolio", "/lead-lag", "/api/health", "/api/leaderboard", "/api/backtest",
                    "/api/resilience", "/api/future-link", "/api/diffusion", "/api/delisting",
                    "/api/market-graph-buy", "/api/buy-screener", "/api/forward-tracker",
                    "/api/robustness-lab", "/api/method-menu", "/api/method-current",
                    "/api/market/universe", "/api/market/quotes", "/api/market/profiles",
                    "/api/market/intraday", "/api/research/buy", "/api/architecture", "/docs",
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
        "market_graph_buy": os.path.exists(os.path.join(DEMO, "market_graph_buy_v2.json")),
        "buy_screener": os.path.exists(os.path.join(DEMO, "buy_screener.json")),
        "forward_tracker": os.path.exists(os.path.join(DEMO, "forward_tracker.json")),
        "robustness_lab": os.path.exists(os.path.join(DEMO, "robustness_lab.json")),
        "method_menu": os.path.exists(os.path.join(DEMO, "method_menu.json")),
        "method_current": os.path.exists(os.path.join(DEMO, "method_current.json")),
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
    """Current S&P 500 members with cached prices for portfolio suggestions."""
    members, membership_as_of = sp500_universe()
    if not members:
        members = tuple(sorted(DEMO_UNIVERSE))
    names = sp500_names()
    return {
        "tickers": list(members),
        "names": {ticker: names.get(ticker, ticker) for ticker in members},
        "demo_universe": list(DEMO_UNIVERSE),
        "membership_as_of": membership_as_of,
        "source": "S&P 500 point-in-time membership" if membership_as_of else "packaged demo universe",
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


INTRADAY_TTL_SECONDS = 60
_INTRADAY_CACHE: dict[tuple[str, str, str], tuple[float, dict]] = {}
INTRADAY_INTERVALS = {"1m", "2m", "5m", "15m", "30m", "60m"}
INTRADAY_PERIODS = {"1d", "5d"}


@app.get("/api/market/validate-trade")
def api_market_validate_trade(ticker: str, date: str, price: float) -> dict:
    """Validate a proposed buy date and cost against cached daily OHLC data."""
    name = normalize_symbol(ticker)
    if name not in known_tickers():
        raise HTTPException(status_code=404, detail=f"no cached prices for {name}")
    try:
        day = pd.Timestamp(date).normalize()
    except (TypeError, ValueError):
        return {"valid": False, "reason": "Enter a valid buy date."}
    if not math.isfinite(price) or price <= 0:
        return {"valid": False, "reason": "Enter a positive average cost."}

    frame = load(name)
    if frame.empty or "Close" not in frame:
        return {"valid": False, "reason": "No cached daily prices for this ticker."}
    frame = frame.sort_index()
    first_date = pd.Timestamp(frame.index[0])
    last_date = pd.Timestamp(frame.index[-1])
    if day < first_date:
        return {
            "valid": False,
            "reason": f"No cached price history before {first_date.date()}; that is the first available session.",
            "first_date": first_date.date().isoformat(),
        }
    if day > last_date:
        return {
            "valid": False,
            "reason": f"No cached close for {day.date()} yet; the latest cached session is {last_date.date()}.",
            "last_date": last_date.date().isoformat(),
        }

    session = day if day in frame.index else None
    if session is None:
        prior = frame.loc[frame.index <= day]
        if prior.empty:
            return {
                "valid": False,
                "reason": f"No cached price history before {day.date()}.",
                "first_date": first_date.date().isoformat(),
            }
        session = pd.Timestamp(prior.index[-1])
        return {
            "valid": False,
            "reason": f"{day.date()} is not a trading session; the nearest prior session is {session.date()}.",
            "first_date": first_date.date().isoformat(),
            "last_date": last_date.date().isoformat(),
        }

    row = frame.loc[session]
    close = _finite_number(row.get("Close"))
    high = _finite_number(row.get("High"))
    low = _finite_number(row.get("Low"))
    if close is None:
        return {"valid": False, "reason": f"No close is cached for {session.date()}."}
    low = low if low is not None else close
    high = high if high is not None else close
    lower = low * 0.995
    upper = high * 1.005
    if not (lower <= price <= upper):
        return {
            "valid": False,
            "reason": (
                f"${price:,.2f} is outside the {session.date()} adjusted range "
                f"${low:,.2f}–${high:,.2f}."
            ),
            "date": session.date().isoformat(),
            "low": round(low, 4),
            "high": round(high, 4),
        }
    return {
        "valid": True,
        "ticker": name,
        "date": session.date().isoformat(),
        "price": float(price),
        "low": round(low, 4),
        "high": round(high, 4),
        "close": round(close, 4),
        "first_date": first_date.date().isoformat(),
        "last_date": last_date.date().isoformat(),
    }


@app.get("/api/market/intraday")
def api_market_intraday(ticker: str, interval: str = "5m", period: str = "1d") -> dict:
    """Recent intraday bars for the one-day or one-week chart range."""
    name = normalize_symbol(ticker)
    if interval not in INTRADAY_INTERVALS:
        raise HTTPException(status_code=400, detail=f"interval must be one of {sorted(INTRADAY_INTERVALS)}")
    if period not in INTRADAY_PERIODS:
        raise HTTPException(status_code=400, detail=f"period must be one of {sorted(INTRADAY_PERIODS)}")
    if name not in known_tickers():
        raise HTTPException(status_code=404, detail=f"no cached prices for {name}")

    key = (name, period, interval)
    now = time.time()
    cached = _INTRADAY_CACHE.get(key)
    if cached and now - cached[0] < INTRADAY_TTL_SECONDS:
        return cached[1]

    try:
        frame = yf.Ticker(name).history(period=period, interval=interval, auto_adjust=True)
    except Exception:
        if cached:
            return cached[1]
        raise HTTPException(status_code=503, detail=f"intraday data unavailable for {name}")

    if frame is None or frame.empty or "Close" not in frame:
        if cached:
            return cached[1]
        return {"ticker": name, "interval": interval, "period": period, "as_of": None, "prices": []}

    closes = pd.to_numeric(frame["Close"], errors="coerce").dropna()
    if closes.empty:
        if cached:
            return cached[1]
        return {"ticker": name, "interval": interval, "period": period, "as_of": None, "prices": []}

    index = pd.to_datetime(closes.index)
    if getattr(index, "tz", None) is not None:
        index = index.tz_convert("America/New_York").tz_localize(None)
    prices = [
        {"date": pd.Timestamp(date).isoformat(), "close": round(float(value), 4)}
        for date, value in zip(index, closes.to_numpy())
    ]
    payload = {
        "ticker": name,
        "interval": interval,
        "period": period,
        "as_of": prices[-1]["date"] if prices else None,
        "prices": prices,
    }
    if len(_INTRADAY_CACHE) > 64:
        _INTRADAY_CACHE.clear()
    _INTRADAY_CACHE[key] = (now, payload)
    return payload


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


PROFILE_LABELS = {
    "risk": "Risk control",
    "return": "Return max",
}


def _profile_key(value: str | None) -> str:
    key = (value or "risk").strip().lower()
    return key if key in PROFILE_LABELS else "risk"


FOCUS_LABELS = {
    "peer": "Peer leaders",
    "momentum": "Momentum leaders",
    "rebound": "Rebound candidates",
}


def _focus_context(profile: str | None) -> tuple[dict, str, str, str, dict]:
    """Load the current focus list without exposing the method machinery in copy."""
    data = _optional_demo_json("method_current.json")
    if not data:
        raise HTTPException(status_code=503, detail="focus list missing; run `make method-current`")
    profile_key = _profile_key(profile)
    method_key = "v2" if profile_key == "risk" else "full"
    state = str(data.get("state") or "gap")
    leg = "rebound" if state == "gsb" else ((data.get("legs") or {}).get(method_key) or "peer")
    return data, profile_key, state, leg, data.get(leg) or {}


def _focus_names(data: dict, leg: str) -> tuple[list[str], dict]:
    leg_data = data.get(leg) or {}
    names = [name for name in (leg_data.get("picks") or []) if name]
    return names, leg_data.get("scores") or {}


def _portfolio_names(tickers: str | None) -> list[str]:
    return list(
        dict.fromkeys(
            normalize_symbol(name)
            for name in (tickers or "").split(",")
            if name.strip()
        )
    )


def _weights_for(count: int, weights: str | None) -> list[float]:
    if count <= 0:
        return []
    values: list[float] = []
    if weights:
        for part in weights.split(","):
            try:
                value = float(part)
            except (TypeError, ValueError):
                value = 0.0
            values.append(max(0.0, value))
    if len(values) != count:
        return [1.0 / count] * count
    total = sum(values)
    if total <= 0:
        return [1.0 / count] * count
    return [value / total for value in values]


def _market_snapshot(names: list[str]) -> tuple[dict, dict]:
    if not names:
        return {}, {}
    try:
        quote_payload = api_market_quotes(",".join(names))
        quotes = {
            item.get("ticker"): item
            for item in (quote_payload.get("quotes") or [])
            if item.get("ticker")
        }
    except Exception:
        quotes = {}
    try:
        profile_payload = api_market_profiles(",".join(names))
        profiles = {
            item.get("ticker"): item
            for item in (profile_payload.get("profiles") or [])
            if item.get("ticker")
        }
    except Exception:
        profiles = {}
    return quotes, profiles


def _profile_note(profile_key: str) -> str:
    if profile_key == "risk":
        return "Risk-control profile: keep single names and sectors capped, and size with volatility in mind."
    return "Return-max profile: higher concentration and volatility are acceptable, but drawdowns can be deeper."


def _portfolio_rows(tickers: list[str], weights: list[float], quotes: dict, profiles: dict) -> list[dict]:
    rows = []
    for ticker, weight in zip(tickers, weights):
        quote = quotes.get(ticker) or {}
        profile = profiles.get(ticker) or {}
        rows.append({
            "ticker": ticker,
            "weight": weight,
            "sector": profile.get("sector") or "—",
            "change_21d": quote.get("change_21d"),
            "change_5d": quote.get("change_5d"),
            "vol": quote.get("realized_vol_30d"),
            "close": quote.get("close"),
            "as_of": quote.get("as_of"),
        })
    return rows


def _sector_weights(rows: list[dict]) -> list[tuple[str, float]]:
    totals: dict[str, float] = {}
    for row in rows:
        totals[row["sector"]] = totals.get(row["sector"], 0.0) + row["weight"]
    return sorted(totals.items(), key=lambda item: item[1], reverse=True)


def _portfolio_as_of(rows: list[dict], fallback: str | None = None) -> str | None:
    for row in rows:
        if row.get("as_of"):
            return row["as_of"]
    return fallback


def _research_buy(risk: str | None = None) -> dict:
    data, profile, state, leg, leg_data = _focus_context(risk)
    names, scores = _focus_names(data, leg)
    label = FOCUS_LABELS.get(leg, leg)
    gsb = data.get("gsb2") or {}
    as_of = leg_data.get("as_of") or data.get("method_inputs_as_of") or "the latest snapshot"
    candidates = [
        {"ticker": name, "score": scores.get(name), "tags": [label]}
        for name in names
    ]
    top = names[0] if names else None
    vix = gsb.get("vix")
    spy = "above" if gsb.get("above_ma") else "below"
    stress = "A stress flag is on" if gsb.get("stress") else "No stress flag is on"
    backdrop = f"VIX {_fmt_num(vix, 1)}; the S&P 500 is {spy} its 20-day average. {stress}."
    headline = (
        "Fresh entry window — rebound candidates are active"
        if state == "gsb"
        else f"The {label.lower()} remain the focus"
    )
    summary_parts = [
        f"The current focus list is {label} as of {as_of}, with {len(candidates)} names.",
        backdrop,
        _profile_note(profile),
    ]
    if top:
        summary_parts.append(f"{top} is the top-ranked name.")
    notes = [
        {"label": "Market backdrop", "text": backdrop},
        {
            "label": "Focus list",
            "text": f"{label} as of {as_of}: {', '.join(names)}." if names else "No names are available right now.",
        },
        {
            "label": "How names are chosen",
            "text": "Names are ranked by relative momentum with a peer-leadership overlay. The list is a candidate set, not a forecast.",
        },
        {"label": "Risk profile", "text": _profile_note(profile)},
    ]
    if data.get("method_inputs_as_of"):
        notes.append({
            "label": "Data timing",
            "text": f"Inputs are as of {data.get('method_inputs_as_of')}; the latest prices are as of {as_of}.",
        })
    return {
        "topic": "buy",
        "profile": profile,
        "as_of": as_of,
        "headline": headline,
        "pick": (
            {
                "ticker": top,
                "label": "Top name",
                "reason": f"Highest-ranked name in the current {label} focus list.",
            }
            if top else None
        ),
        "summary": " ".join(summary_parts),
        "candidates": candidates,
        "notes": notes,
        "caveat": (
            "This is research, not investment advice. The list is a candidate set, not a "
            "validated buy list. The demo never places trades."
        ),
        "sources": ["focus list snapshot", "market panel", "market quotes"],
    }


def _research_sell(
    tickers: str | None = None,
    profile: str | None = None,
    weights: str | None = None,
) -> dict:
    data, profile_key, state, leg, leg_data = _focus_context(profile)
    focus_names, focus_scores = _focus_names(data, leg)
    label = FOCUS_LABELS.get(leg, leg)
    requested = _portfolio_names(tickers)
    if not requested:
        return {
            "topic": "sell",
            "profile": profile_key,
            "as_of": data.get("method_inputs_as_of"),
            "headline": "No portfolio holdings to review",
            "summary": "Add at least one position to your portfolio before reviewing it.",
            "candidates": [],
            "notes": [],
            "caveat": "This is research, not investment advice.",
            "sources": ["focus list snapshot", "market quotes"],
        }

    row_weights = _weights_for(len(requested), weights)
    quotes, profiles = _market_snapshot(requested)
    rows = _portfolio_rows(requested, row_weights, quotes, profiles)
    for row in rows:
        name = row["ticker"]
        in_focus = name in focus_names
        rank = focus_names.index(name) + 1 if in_focus else None
        change = row["change_21d"]
        vol = row["vol"] or 0.0
        other = [
            FOCUS_LABELS[key]
            for key in ("peer", "momentum", "rebound")
            if key != leg and name in (data.get(key) or {}).get("picks", [])
        ]
        if in_focus and not ((change is not None and change < -0.15) or vol > 0.6):
            status = "Hold"
        elif not in_focus and change is not None and change >= 0:
            status = "Watch"
        else:
            status = "Review"
        row.update({
            "in_focus": in_focus,
            "rank": rank,
            "other": other,
            "status": status,
            "attention": (
                (0.0 if in_focus else 1.0)
                + max(0.0, -(change or 0.0)) / 0.20
                + min(vol, 1.5) / 1.5
            ),
        })

    rows.sort(key=lambda row: row["attention"], reverse=True)
    in_names = [row["ticker"] for row in rows if row["in_focus"]]
    out_names = [row["ticker"] for row in rows if not row["in_focus"]]
    review_rows = [row for row in rows if row["status"] == "Review"]
    pick_row = (review_rows or [row for row in rows if not row["in_focus"]] or rows)[0]
    pick_ticker = pick_row["ticker"]

    reason_parts = []
    if pick_row["in_focus"]:
        reason_parts.append(f"It remains in the {label} focus list at #{pick_row['rank']}.")
    else:
        reason_parts.append(f"It is outside the current {label} focus list.")
    if pick_row["change_21d"] is not None:
        reason_parts.append(f"The 21-day return is {_fmt_pct(pick_row['change_21d'])}.")
    if pick_row["vol"] is not None:
        reason_parts.append(f"30-day volatility is {_fmt_pct(pick_row['vol'])} annualized.")
    if pick_row["status"] == "Review":
        reason_parts.append("Momentum or risk is stretched enough to warrant a closer look.")

    summary_parts = [
        f"I compared {len(requested)} holding{'s' if len(requested) != 1 else ''} with the current {label} focus list.",
        f"{len(in_names)} {'is' if len(in_names) == 1 else 'are'} still in the list"
        + (f"; {len(out_names)} {'is' if len(out_names) == 1 else 'are'} outside it" if out_names else "")
        + ".",
    ]
    if pick_row["status"] == "Review":
        summary_parts.append(f"{pick_ticker} is the first name to review.")
    elif out_names:
        summary_parts.append(f"{pick_ticker} is the most notable name outside the list.")
    else:
        summary_parts.append(f"{pick_ticker} has the highest risk in an otherwise in-focus portfolio.")

    notes = []
    notes.append({
        "label": "Still in focus",
        "text": _join_names(in_names) if in_names else "None of the holdings are in the current focus list.",
    })
    notes.append({
        "label": "Outside focus",
        "text": _join_names(out_names) if out_names else "All holdings are still in the current focus list.",
    })
    notes.append({
        "label": "How to use this",
        "text": (
            "Hold names that remain in the list; review names that have dropped out or "
            "show weak momentum. A review is not a sell call or a forecast."
        ),
    })
    notes.append({"label": "Risk profile", "text": _profile_note(profile_key)})

    candidates = []
    for row in rows:
        tags = []
        if row["in_focus"]:
            tags.append(f"In focus #{row['rank']}")
        else:
            tags.append("Outside focus")
            if row["other"]:
                tags.append(f"Also in {_join_names(row['other'])}")
        if row["change_21d"] is not None:
            tags.append(f"21d {_fmt_pct(row['change_21d'])}")
        if row["vol"] is not None:
            tags.append(f"30d vol {_fmt_pct(row['vol'])}")
        tags.append(f"weight {_fmt_pct(row['weight'])}")
        tags.append(row["status"])
        candidates.append({"ticker": row["ticker"], "tags": tags})

    as_of = _portfolio_as_of(rows, data.get("method_inputs_as_of"))
    if review_rows:
        headline = f"Portfolio review: {pick_ticker} needs a closer look"
    elif out_names:
        headline = f"Portfolio review: {len(out_names)} holding{'s' if len(out_names) != 1 else ''} outside the focus list"
    else:
        headline = f"Portfolio review: all {len(requested)} holdings are still in focus"

    return {
        "topic": "sell",
        "profile": profile_key,
        "as_of": as_of,
        "headline": headline,
        "pick": {
            "ticker": pick_ticker,
            "label": "Needs attention",
            "reason": " ".join(reason_parts),
        },
        "summary": " ".join(summary_parts),
        "candidates": candidates,
        "notes": notes,
        "caveat": (
            "This is a portfolio review, not a sell recommendation or a forecast. "
            "Consider taxes, cost basis, your thesis, position size, and the rest of the portfolio before acting."
        ),
        "sources": ["focus list snapshot", "market quotes", "company profiles"],
    }


def _research_portfolio_risk(
    tickers: str | None = None,
    profile: str | None = None,
    weights: str | None = None,
) -> dict:
    profile_key = _profile_key(profile)
    names = _portfolio_names(tickers)
    if not names:
        return {
            "topic": "risk",
            "profile": profile_key,
            "headline": "No portfolio holdings to assess",
            "summary": "Add at least one position to your portfolio first.",
            "candidates": [],
            "notes": [],
            "caveat": "This is research, not investment advice.",
            "sources": ["market quotes", "company profiles"],
        }
    row_weights = _weights_for(len(names), weights)
    quotes, profiles = _market_snapshot(names)
    rows = _portfolio_rows(names, row_weights, quotes, profiles)
    rows.sort(key=lambda row: row["weight"], reverse=True)
    top = rows[0]
    top_three = sum(row["weight"] for row in rows[:3])
    sector_rows = _sector_weights(rows)
    top_sector, top_sector_weight = sector_rows[0] if sector_rows else ("—", 0.0)
    vol_rows = [row for row in rows if row["vol"] is not None]
    weighted_vol = sum(row["weight"] * row["vol"] for row in vol_rows) if vol_rows else None
    largest_vol = max(vol_rows, key=lambda row: row["vol"]) if vol_rows else None
    concentrated = top["weight"] >= 0.30 or top_sector_weight >= 0.45
    headline = (
        f"Concentration is high: {top['ticker']} is {top['weight']:.1%} of the portfolio"
        if concentrated
        else f"Risk is spread across {len(rows)} holdings"
    )
    summary_parts = [
        f"The largest position is {top['ticker']} at {top['weight']:.1%}; the top three are {top_three:.1%}.",
    ]
    if sector_rows:
        summary_parts.append(
            f"{top_sector} is the largest sector at {top_sector_weight:.1%}."
        )
    if weighted_vol is not None:
        summary_parts.append(f"Weighted 30-day volatility is {_fmt_pct(weighted_vol)}.")
    notes = [
        {
            "label": "Concentration",
            "text": f"{top['ticker']} is {top['weight']:.1%}; the top three holdings are {top_three:.1%} of the portfolio.",
        },
    ]
    if sector_rows:
        notes.append({
            "label": "Sector mix",
            "text": ", ".join(f"{sector} {weight:.1%}" for sector, weight in sector_rows[:4]) + ".",
        })
    if weighted_vol is not None:
        text = f"Weighted 30-day volatility is {_fmt_pct(weighted_vol)}."
        if largest_vol:
            text += f" The highest-volatility holding is {largest_vol['ticker']} at {_fmt_pct(largest_vol['vol'])}."
        notes.append({"label": "Volatility", "text": text})
    notes.append({"label": "Risk profile", "text": _profile_note(profile_key)})
    candidates = [
        {
            "ticker": row["ticker"],
            "tags": [
                f"weight {row['weight']:.1%}",
                row["sector"],
                f"30d vol {_fmt_pct(row['vol'])}" if row["vol"] is not None else "30d vol —",
                f"21d {_fmt_pct(row['change_21d'])}" if row["change_21d"] is not None else "21d —",
            ],
        }
        for row in rows
    ]
    return {
        "topic": "risk",
        "profile": profile_key,
        "as_of": _portfolio_as_of(rows),
        "headline": headline,
        "pick": {
            "ticker": top["ticker"],
            "label": "Largest position",
            "reason": f"{top['ticker']} is {top['weight']:.1%} of the portfolio.",
        },
        "summary": " ".join(summary_parts),
        "candidates": candidates,
        "notes": notes,
        "caveat": (
            "This is a snapshot of position and sector concentration, not investment advice. "
            "It does not model taxes, correlations, or your time horizon."
        ),
        "sources": ["market quotes", "company profiles"],
    }


def _research_sell_impact(
    ticker: str | None = None,
    tickers: str | None = None,
    profile: str | None = None,
    weights: str | None = None,
) -> dict:
    profile_key = _profile_key(profile)
    names = _portfolio_names(tickers)
    if not names:
        raise HTTPException(status_code=400, detail="portfolio tickers are required")
    target = normalize_symbol(ticker or "")
    if target not in names:
        raise HTTPException(status_code=400, detail="that ticker is not in the portfolio")
    data, _, _, leg, _ = _focus_context(profile)
    focus_names, focus_scores = _focus_names(data, leg)
    label = FOCUS_LABELS.get(leg, leg)
    row_weights = _weights_for(len(names), weights)
    quotes, profiles = _market_snapshot(names)
    rows = _portfolio_rows(names, row_weights, quotes, profiles)
    target_row = next(row for row in rows if row["ticker"] == target)
    remaining = [row for row in rows if row["ticker"] != target]
    cash = target_row["weight"]
    remaining_weight = sum(row["weight"] for row in remaining)
    before_sectors = _sector_weights(rows)
    after_sectors = _sector_weights(remaining)
    after_top = max(remaining, key=lambda row: row["weight"]) if remaining else None
    after_top_three = sum(row["weight"] for row in sorted(remaining, key=lambda row: row["weight"], reverse=True)[:3])
    target_in_focus = target in focus_names
    target_rank = focus_names.index(target) + 1 if target_in_focus else None
    headline = (
        f"Selling {target} would leave {cash:.1%} in cash"
        + (f" and reduce {after_sectors[0][0]} to {after_sectors[0][1]:.1%}" if after_sectors else "")
    )
    summary_parts = [
        f"{target} is {cash:.1%} of the portfolio. Selling it would leave {len(remaining)} holding"
        f"{'s' if len(remaining) != 1 else ''} and {cash:.1%} in cash."
    ]
    if remaining_weight:
        summary_parts.append(f"The remaining invested weight is {remaining_weight:.1%}.")
    if after_top:
        summary_parts.append(
            f"The largest remaining position would be {after_top['ticker']} at {after_top['weight']:.1%}; "
            f"the new top three would be {after_top_three:.1%}."
        )
    notes = [
        {
            "label": "What changes",
            "text": (
                f"Cash rises to {cash:.1%}; the portfolio goes from {len(rows)} to {len(remaining)} holdings."
                + (f" {after_top['ticker']} becomes the largest position at {after_top['weight']:.1%}." if after_top else "")
            ),
        },
    ]
    if after_sectors:
        notes.append({
            "label": "Sector mix after",
            "text": ", ".join(f"{sector} {weight:.1%}" for sector, weight in after_sectors[:4]) + ".",
        })
    if target_in_focus:
        notes.append({
            "label": "What you give up",
            "text": f"{target} is currently #{target_rank} in the {label} focus list.",
        })
    else:
        notes.append({
            "label": "What you give up",
            "text": f"{target} is already outside the current {label} focus list; this is mostly a cash and concentration change.",
        })
    notes.append({
        "label": "Considerations",
        "text": "Taxes, cost basis, your thesis, and re-entry timing can matter more than the weight change. This is not a sell recommendation.",
    })
    candidates = [
        {
            "ticker": row["ticker"],
            "tags": [
                f"weight {row['weight']:.1%}",
                row["sector"],
                f"21d {_fmt_pct(row['change_21d'])}" if row["change_21d"] is not None else "21d —",
            ],
        }
        for row in sorted(remaining, key=lambda row: row["weight"], reverse=True)
    ]
    return {
        "topic": "sell-impact",
        "profile": profile_key,
        "as_of": _portfolio_as_of(rows),
        "headline": headline,
        "summary": " ".join(summary_parts),
        "candidates": candidates,
        "notes": notes,
        "caveat": (
            "This is a weight-impact snapshot, not a recommendation to sell. It does not "
            "model taxes, transaction costs, or what you would do with the cash."
        ),
        "sources": ["focus list snapshot", "market quotes", "company profiles"],
    }


def _research_compare(tickers: str | None = None, profile: str | None = None) -> dict:
    data, profile_key, state, leg, leg_data = _focus_context(profile)
    focus_names, focus_scores = _focus_names(data, leg)
    names = _portfolio_names(tickers) or focus_names
    names = names[:12]
    if not names:
        return {
            "topic": "compare",
            "profile": profile_key,
            "headline": "No candidates to compare",
            "summary": "Run a buy query first so there is a candidate list.",
            "candidates": [],
            "notes": [],
            "caveat": "This is research, not investment advice.",
            "sources": [],
        }
    quotes, profiles = _market_snapshot(names)
    rows = _portfolio_rows(names, [0.0] * len(names), quotes, profiles)
    table_rows = []
    for row in sorted(rows, key=lambda item: focus_scores.get(item["ticker"], -99), reverse=True):
        rank = focus_names.index(row["ticker"]) + 1 if row["ticker"] in focus_names else None
        table_rows.append([
            row["ticker"],
            _fmt_num(focus_scores.get(row["ticker"]), 3) if row["ticker"] in focus_scores else "—",
            _fmt_pct(row["change_21d"]) if row["change_21d"] is not None else "—",
            _fmt_pct(row["vol"]) if row["vol"] is not None else "—",
            row["sector"],
            f"#{rank}" if rank else "—",
        ])
    leader = max(
        (row for row in rows if row["change_21d"] is not None),
        key=lambda row: row["change_21d"],
        default=None,
    )
    headline = f"Comparing {len(names)} candidates"
    summary = (
        f"These are the names currently under consideration. "
        f"The table orders them by relative-strength score; "
        f"{leader['ticker'] + ' has the strongest 21-day move at ' + _fmt_pct(leader['change_21d']) if leader else 'Price data is limited'}."
    )
    return {
        "topic": "compare",
        "profile": profile_key,
        "as_of": _portfolio_as_of(rows, data.get("method_inputs_as_of")),
        "headline": headline,
        "summary": summary,
        "table": {
            "columns": ["Ticker", "Score", "21d", "30d vol", "Sector", "Focus"],
            "rows": table_rows,
        },
        "candidates": [],
        "notes": [
            {
                "label": "How to read it",
                "text": "Score is relative strength within the focus list; 21d is the recent price move; 30d vol is annualized realized volatility; Focus shows the current rank.",
            },
            {"label": "Risk profile", "text": _profile_note(profile_key)},
        ],
        "caveat": "This is a comparison, not a ranking of future returns or investment advice.",
        "sources": ["focus list snapshot", "market quotes", "company profiles"],
    }


def _research_sizing(
    tickers: str | None = None,
    profile: str | None = None,
    value: float | None = None,
) -> dict:
    data, profile_key, state, leg, leg_data = _focus_context(profile)
    focus_names, focus_scores = _focus_names(data, leg)
    names = (_portfolio_names(tickers) or focus_names)[:10]
    if not names:
        return {
            "topic": "sizing",
            "profile": profile_key,
            "headline": "No names to size",
            "summary": "Run a buy query first so there is a candidate list.",
            "candidates": [],
            "notes": [],
            "caveat": "This is research, not investment advice.",
            "sources": [],
        }
    weight = 1.0 / len(names)
    amount = float(value) * weight if value and value > 0 else None
    candidates = []
    for index, name in enumerate(names, start=1):
        tags = [f"{weight:.1%} weight"]
        if amount is not None:
            tags.append(f"${amount:,.0f}")
        if name in focus_scores:
            tags.append(f"score {_fmt_num(focus_scores.get(name), 3)}")
        candidates.append({"ticker": name, "tags": tags})
    summary = (
        f"An equal-weight starter across these {len(names)} names would put {weight:.1%} in each. "
        + (f"On ${float(value):,.0f}, that is about ${amount:,.0f} per name. " if amount is not None else "")
        + "This is a neutral starting point, not a recommendation."
    )
    return {
        "topic": "sizing",
        "profile": profile_key,
        "as_of": data.get("method_inputs_as_of"),
        "headline": f"Equal-weight starter: {weight:.1%} in each of {len(names)} names",
        "summary": summary,
        "candidates": candidates,
        "notes": [
            {
                "label": "Position sizing",
                "text": "Equal weight avoids overconcentrating in the top-scored name, but it is not optimized for volatility.",
            },
            {
                "label": "Cash buffer",
                "text": "If you want dry powder, scale the whole basket down rather than changing the relative weights.",
            },
            {"label": "Risk profile", "text": _profile_note(profile_key)},
        ],
        "caveat": (
            "This is an illustrative allocation, not investment advice. It ignores taxes, "
            "transaction costs, correlations, and your actual risk capacity."
        ),
        "sources": ["focus list snapshot", "market quotes"],
    }

def _research_market(risk: str | None = None) -> dict:
    profile = _profile_key(risk)
    sectors = _optional_demo_json("sectors100.json")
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
                    f"The median return ({_fmt_pct(median_21d)}) is {'above' if median_21d > average_21d else 'below'} "
                    f"the average ({_fmt_pct(average_21d)}).",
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
    notes.append({
        "label": "Risk profile",
        "text": {
            "risk": "Risk-control profile: watch drawdown and position size as breadth narrows.",
            "return": "Return-max profile: breadth and leadership lead; expect wider swings.",
        }[profile],
    })

    return {
        "topic": "market",
        "profile": profile,
        "as_of": as_of,
        "headline": headline,
        "summary": " ".join(summary_parts),
        "candidates": candidates,
        "sectors": sorted({sector for sector in sectors.values() if sector}),
        "notes": notes,
        "caveat": (
            "This is a cross-sectional snapshot of the packaged 100-name universe over 21 sessions, "
            "not a forecast. It describes what has happened, not what will happen next."
        ),
        "sources": ["closes100.csv", "sectors100.json"],
    }


def _sector_frame(name: str) -> tuple[pd.DataFrame, pd.Series, str]:
    sectors = _optional_demo_json("sectors100.json")
    target = next((sector for sector in set(sectors.values()) if sector.lower() == name.lower()), None)
    if not target:
        raise HTTPException(status_code=404, detail="unknown sector")
    try:
        closes = demo_closes()
    except Exception:
        closes = pd.DataFrame()
    if closes.empty or len(closes) < 22:
        raise HTTPException(status_code=503, detail="market history missing; run `make demo-assets`")
    names = [ticker for ticker, sector in sectors.items() if sector == target and ticker in closes.columns]
    if not names:
        raise HTTPException(status_code=404, detail="no cached names for that sector")
    return closes[names], closes, target


def _research_sector(name: str | None = None, risk: str | None = None) -> dict:
    profile = _profile_key(risk)
    if not name:
        raise HTTPException(status_code=400, detail="sector is required")
    frame, closes, target = _sector_frame(name)
    latest = frame.iloc[-1]
    ret21 = (latest / frame.iloc[-22] - 1).dropna()
    ret5 = (latest / frame.iloc[-6] - 1).dropna() if len(frame) >= 6 else pd.Series(dtype=float)
    average = float(ret21.mean())
    breadth = float((ret21 > 0).mean())
    average_5d = float(ret5.mean()) if not ret5.empty else None
    breadth_5d = float((ret5 > 0).mean()) if not ret5.empty else None
    volumes = (frame.pct_change().tail(30).std(ddof=1) * (252 ** 0.5)).dropna()
    ordered = ret21.sort_values(ascending=False)
    leaders = ordered.head(6)
    laggards = ordered.tail(3).sort_values()
    candidates = []
    for ticker, value in leaders.items():
        tags = [f"21d {_fmt_pct(value)}"]
        if ticker in ret5:
            tags.append(f"5d {_fmt_pct(ret5.get(ticker))}")
        if ticker in volumes:
            tags.append(f"30d vol {_fmt_pct(volumes.get(ticker))}")
        candidates.append({"ticker": ticker, "tags": tags})
    as_of = pd.Timestamp(frame.index[-1]).date().isoformat()
    headline = f"{target}: {average:+.1%} over 21 sessions, {breadth:.0%} positive"
    summary_parts = [
        f"{target} is {average:+.1%} over 21 sessions, with {breadth:.0%} of its {len(frame.columns)} names positive.",
    ]
    if average_5d is not None and breadth_5d is not None:
        summary_parts.append(f"Over five sessions the sector is {average_5d:+.1%}, with {breadth_5d:.0%} positive.")
    summary_parts.append(f"Leaders: {_join_names(list(leaders.index))}. Laggards: {_join_names(list(laggards.index))}.")
    notes = [
        {
            "label": "Breadth",
            "text": f"{int(round(breadth * len(frame.columns)))} of {len(frame.columns)} names are positive over 21 sessions.",
        },
        {
            "label": "Leaders and laggards",
            "text": "Best: " + ", ".join(f"{ticker} {_fmt_pct(value)}" for ticker, value in leaders.items())
                    + ". Worst: " + ", ".join(f"{ticker} {_fmt_pct(value)}" for ticker, value in laggards.items()) + ".",
        },
        {
            "label": "Volatility",
            "text": f"Median 30-day realized volatility in the sector is {_fmt_pct(volumes.median())}."
                    if not volumes.empty else "Volatility data is limited for this sector.",
        },
    ]
    return {
        "topic": "sector",
        "profile": profile,
        "as_of": as_of,
        "headline": headline,
        "pick": (
            {"ticker": leaders.index[0], "label": "Sector leader", "reason": f"Strongest 21-day move in {target}."}
            if len(leaders) else None
        ),
        "summary": " ".join(summary_parts),
        "candidates": candidates,
        "notes": notes,
        "caveat": "This is a sector snapshot, not a forecast or investment advice.",
        "sources": ["closes100.csv", "sectors100.json"],
    }


def _market_tape() -> dict:
    try:
        closes = demo_closes()
    except Exception:
        closes = pd.DataFrame()
    if closes.empty or len(closes) < 22:
        raise HTTPException(status_code=503, detail="market history missing; run `make demo-assets`")
    latest = closes.iloc[-1]
    ret21 = (latest / closes.iloc[-22] - 1).dropna()
    ret5 = (latest / closes.iloc[-6] - 1).dropna() if len(closes) >= 6 else pd.Series(dtype=float)
    ma20 = closes.tail(20).mean().iloc[-1]
    above20 = (latest > ma20).dropna()
    timing = (_optional_demo_json("buy_screener.json").get("timing") or {}).get("current_status") or {}
    return {
        "as_of": pd.Timestamp(closes.index[-1]).date().isoformat(),
        "ret21": ret21,
        "ret5": ret5,
        "vix": timing.get("vix"),
        "spy_above_ma": timing.get("above_ma"),
        "above20": float(above20.mean()) if len(above20) else None,
    }


def _research_fear(risk: str | None = None) -> dict:
    profile = _profile_key(risk)
    tape = _market_tape()
    ret21 = tape["ret21"]
    ret5 = tape["ret5"]
    breadth_21d = float((ret21 > 0).mean())
    breadth_5d = float((ret5 > 0).mean()) if not ret5.empty else None
    average_21d = float(ret21.mean())
    average_5d = float(ret5.mean()) if not ret5.empty else None
    vix = tape["vix"]
    vix_value = float(vix) if vix is not None else None
    if (vix_value is not None and vix_value >= 30) or breadth_21d < 0.25:
        label = "Fear is high"
    elif (vix_value is not None and vix_value >= 22) or breadth_21d < 0.45:
        label = "Fear is elevated"
    elif (vix_value is not None and vix_value >= 16) or breadth_21d < 0.55:
        label = "Fear is moderate"
    else:
        label = "Fear is calm"
    headline = f"{label}: VIX {_fmt_num(vix_value, 1)}, {breadth_21d:.0%} breadth"
    summary_parts = [
        f"VIX is {_fmt_num(vix_value, 1)}; {breadth_21d:.0%} of the universe is positive over 21 sessions, "
        f"with an average move of {average_21d:+.1%}.",
    ]
    if breadth_5d is not None and average_5d is not None:
        summary_parts.append(
            f"Over the last five sessions, {breadth_5d:.0%} are positive and the average move is {average_5d:+.1%}."
        )
    if tape["above20"] is not None:
        summary_parts.append(f"{tape['above20']:.0%} of names are above their 20-day average.")
    notes = [
        {
            "label": "VIX",
            "text": f"VIX is {_fmt_num(vix_value, 1)}. It is a gauge of expected volatility, not a directional forecast.",
        },
        {
            "label": "Breadth",
            "text": f"{breadth_21d:.0%} of names are positive over 21 sessions"
                    + (f"; {breadth_5d:.0%} over the last five." if breadth_5d is not None else "."),
        },
        {
            "label": "What it means",
            "text": "Elevated fear often comes with wider day-to-day swings. It can create opportunities, but it is not a timing signal by itself.",
        },
    ]
    candidates = []
    laggards = ret21.sort_values().head(6)
    for ticker, value in laggards.items():
        tags = [f"21d {_fmt_pct(value)}"]
        if ticker in ret5:
            tags.append(f"5d {_fmt_pct(ret5.get(ticker))}")
        candidates.append({"ticker": ticker, "tags": tags})
    return {
        "topic": "fear",
        "profile": profile,
        "as_of": tape["as_of"],
        "headline": headline,
        "summary": " ".join(summary_parts),
        "candidates": candidates,
        "notes": notes,
        "caveat": "This is a market-fear snapshot, not a forecast or investment advice.",
        "sources": ["closes100.csv", "market timing snapshot"],
    }


def _research_outlook(risk: str | None = None) -> dict:
    profile = _profile_key(risk)
    tape = _market_tape()
    ret21 = tape["ret21"]
    ret5 = tape["ret5"]
    sectors = _optional_demo_json("sectors100.json")
    breadth_21d = float((ret21 > 0).mean())
    breadth_5d = float((ret5 > 0).mean()) if not ret5.empty else None
    average_21d = float(ret21.mean())
    average_5d = float(ret5.mean()) if not ret5.empty else None
    vix_value = float(tape["vix"]) if tape["vix"] is not None else None
    if average_5d is not None and average_5d > 0 and (breadth_5d or 0) >= 0.5:
        label = "The tape is improving"
    elif average_5d is not None and average_5d > average_21d and (breadth_5d or 0) >= breadth_21d:
        label = "The tape is stabilizing"
    elif average_5d is not None and average_5d < 0 and (breadth_5d or 0) < 0.30:
        label = "The tape is still under pressure"
    else:
        label = "The tape is mixed"
    sector_returns = {}
    for ticker, value in ret21.items():
        sector = sectors.get(ticker)
        if sector:
            sector_returns.setdefault(sector, []).append(float(value))
    ranked_sectors = sorted(
        ((sector, sum(values) / len(values)) for sector, values in sector_returns.items()),
        key=lambda item: item[1],
        reverse=True,
    )
    headline = (
        f"{label}: {breadth_5d:.0%} of names positive over five sessions"
        if breadth_5d is not None else label
    )
    summary_parts = [
        f"Over 21 sessions the universe is {average_21d:+.1%}, with {breadth_21d:.0%} of names positive.",
    ]
    if average_5d is not None and breadth_5d is not None:
        summary_parts.append(
            f"Over five sessions it is {average_5d:+.1%}, with {breadth_5d:.0%} positive."
        )
    if ranked_sectors:
        summary_parts.append(
            f"Leadership is in {ranked_sectors[0][0]} ({ranked_sectors[0][1]:+.1%}); "
            f"the weakest sector is {ranked_sectors[-1][0]} ({ranked_sectors[-1][1]:+.1%})."
        )
    summary_parts.append(f"VIX is {_fmt_num(vix_value, 1)}.")
    notes = [
        {
            "label": "What is improving",
            "text": (
                f"The five-session move ({average_5d:+.1%}) is stronger than the 21-session trend "
                f"({average_21d:+.1%})." if average_5d is not None and average_5d > average_21d
                else f"The five-session move ({_fmt_pct(average_5d)}) is not yet better than the 21-session trend ({_fmt_pct(average_21d)})."
            ),
        },
        {
            "label": "What is still weak",
            "text": (
                f"Only {breadth_21d:.0%} of names are positive over 21 sessions; breadth is the main thing to watch."
                if breadth_21d < 0.5 else f"Breadth is constructive at {breadth_21d:.0%} positive over 21 sessions."
            ),
        },
        {
            "label": "Possible paths",
            "text": (
                "If breadth climbs above 50% while VIX stays under 20, the recent weakness looks more like a pause. "
                "If VIX pushes above 25 and breadth stays below 30%, pressure is broadening. "
                "A rotation back into the leading sectors would be a repair signal; continued defensive leadership would keep the tape cautious. "
                "These are scenarios, not a forecast."
            ),
        },
    ]
    leaders = ret21.sort_values(ascending=False).head(6)
    candidates = []
    for ticker, value in leaders.items():
        tags = [f"21d {_fmt_pct(value)}"]
        sector = sectors.get(ticker)
        if sector:
            tags.append(sector)
        if ticker in ret5:
            tags.append(f"5d {_fmt_pct(ret5.get(ticker))}")
        candidates.append({"ticker": ticker, "tags": tags})
    return {
        "topic": "outlook",
        "profile": profile,
        "as_of": tape["as_of"],
        "headline": headline,
        "summary": " ".join(summary_parts),
        "candidates": candidates,
        "notes": notes,
        "caveat": (
            "This is scenario framing built from recent breadth, sector, and volatility data. "
            "It is not a forecast or investment advice."
        ),
        "sources": ["closes100.csv", "sectors100.json", "market timing snapshot"],
    }


LEG_LABELS = {
    "peer": "Peer (lead-lag)",
    "momentum": "Momentum",
    "rebound": "Rebound",
}


def _money_b(value) -> str:
    if value is None:
        return "—"
    return f"${float(value) / 1e9:,.1f}B"


def _fmt_market_cap(value) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if abs(number) >= 1e12:
        return f"${number / 1e12:,.1f}T"
    if abs(number) >= 1e9:
        return f"${number / 1e9:,.1f}B"
    if abs(number) >= 1e6:
        return f"${number / 1e6:,.1f}M"
    return f"${number:,.0f}"


def _research_stock(ticker: str | None, risk: str | None = None) -> dict:
    if not ticker:
        raise HTTPException(status_code=400, detail="ticker is required")
    name = normalize_symbol(ticker)
    data, profile_key, state, current_leg, leg_data = _focus_context(risk)
    focus_names, focus_scores = _focus_names(data, current_leg)
    label = FOCUS_LABELS.get(current_leg, current_leg)
    in_focus = name in focus_names
    rank = focus_names.index(name) + 1 if in_focus else None
    score = focus_scores.get(name)
    other = [
        FOCUS_LABELS[key]
        for key in ("peer", "momentum", "rebound")
        if key != current_leg and name in (data.get(key) or {}).get("picks", [])
    ]

    try:
        quote_payload = api_market_quotes(name)
    except HTTPException as exc:
        raise HTTPException(status_code=404, detail=f"No cached market data for {name}.") from exc
    quote = (quote_payload.get("quotes") or [None])[0]
    try:
        profile = (api_market_profiles(name).get("profiles") or [None])[0]
    except Exception:
        profile = None
    try:
        fundamentals = api_market_fundamentals(name)
    except Exception:
        fundamentals = {}
    sector = (profile or {}).get("sector") or "—"
    pe = (profile or {}).get("pe_ratio")
    high = (quote or {}).get("high_52w")
    low = (quote or {}).get("low_52w")
    close = (quote or {}).get("close")
    from_high = (close / high - 1) if close and high else None
    from_low = (close / low - 1) if close and low else None
    method_key = "v2" if profile_key == "risk" else "full"
    method_info = (data.get("method") or {}).get(method_key) or {}
    state_label = "GSB-2 stress window" if state == "gsb" else "Gap-date switch"

    optimistic: list[str] = []
    skeptical: list[str] = []

    def add_reason(target: list[str], text: str) -> None:
        if text and text not in target:
            target.append(text)

    if in_focus:
        add_reason(optimistic, f"The method ranks it #{rank} in the current {label} leg, so it passes the live focus screen.")
    else:
        add_reason(skeptical, f"It is not in the current {label} focus list, so the method is not selecting it today.")
    if other:
        add_reason(optimistic, f"It also appears in {_join_names(other)}, so more than one sleeve would consider it.")

    change_5d = (quote or {}).get("change_5d")
    change_21d = (quote or {}).get("change_21d")
    realized_vol = (quote or {}).get("realized_vol_30d")
    if change_21d is not None:
        if change_21d > 0:
            add_reason(optimistic, f"The 21-day move is {_fmt_pct(change_21d)}, positive momentum that the momentum side of the method rewards.")
        else:
            add_reason(skeptical, f"The 21-day move is {_fmt_pct(change_21d)}, negative momentum that works against the momentum side of the method.")
    if change_5d is not None:
        if change_5d > 0:
            add_reason(optimistic, f"The 5-day move is {_fmt_pct(change_5d)}, showing near-term strength.")
        else:
            add_reason(skeptical, f"The 5-day move is {_fmt_pct(change_5d)}, showing near-term weakness.")
    if from_high is not None:
        if from_high > -0.05:
            add_reason(optimistic, f"It is within {abs(from_high):.1%} of its 52-week high, so the price trend has not broken down.")
        elif from_high < -0.15:
            add_reason(skeptical, f"It is {abs(from_high):.0%} below its 52-week high, so the trend is damaged.")
    if from_low is not None and from_low > 0.2:
        add_reason(optimistic, f"It is {from_low:.0%} above its 52-week low, so the longer-term range is intact.")
    if realized_vol is not None:
        if realized_vol > 0.35:
            add_reason(skeptical, f"30-day volatility is {_fmt_pct(realized_vol)} annualized, high enough that the risk-controlled method may cut position size.")
        elif realized_vol < 0.22:
            add_reason(optimistic, f"30-day volatility is {_fmt_pct(realized_vol)} annualized, relatively calm for the risk-controlled method.")
    if pe is not None:
        if pe > 35:
            add_reason(skeptical, f"Trailing P/E is {_fmt_num(pe, 2)}, a rich valuation that leaves less room for disappointment.")
        elif 0 < pe < 22:
            add_reason(optimistic, f"Trailing P/E is {_fmt_num(pe, 2)}, a relatively modest valuation.")
    if fundamentals.get("available"):
        net_income = fundamentals.get("net_income")
        if net_income is not None and net_income > 0:
            add_reason(optimistic, f"The latest annual filing shows positive net income of {_money_b(net_income)}.")
        elif net_income is not None and net_income <= 0:
            add_reason(skeptical, f"The latest annual filing shows negative net income of {_money_b(net_income)}.")

    # Method-level caveats make the skeptical side useful even when the stock
    # passes every screen.
    add_reason(skeptical, "The focus list is a ranking screen, not a validated forecast or a buy recommendation.")
    add_reason(skeptical, "The selected leg can change at the next 5-session focus snapshot.")
    add_reason(optimistic, f"The {state_label.lower()} is part of the method's defined timing engine, not a discretionary trade.")
    add_reason(optimistic, "The stock is inside the tradable S&P 500 universe with current cached market data.")
    while len(optimistic) < 2:
        add_reason(optimistic, "The method still treats it as part of the investable universe for monitoring.")
    while len(skeptical) < 2:
        add_reason(skeptical, "The view is based on cached data and can change when the panel refreshes.")

    method_context = {
        "profile": PROFILE_LABELS.get(profile_key, profile_key),
        "method": method_info.get("name") or f"{PROFILE_LABELS.get(profile_key, profile_key)} method",
        "method_role": method_info.get("role"),
        "description": method_info.get("description"),
        "rules": (
            "GSB-2 timing runs first; the rebound sleeve is used during GSB-2 stress; "
            "otherwise the gap-date switch chooses between peer leadership and risk-adjusted momentum. "
            + (method_info.get("description") or "")
        ).strip(),
        "overview": (
            "The method sets a market-stress backdrop, uses the rebound sleeve during stress, "
            "and otherwise chooses between peer leadership and risk-adjusted momentum. "
            "Risk control emphasizes smaller, steadier exposure; return max allows larger swings."
        ),
        "state": state,
        "state_label": state_label,
        "current_leg": label,
        "focus_rank": rank,
        "focus_score": score,
        "other_legs": other,
    }

    headline = (
        f"{name} — {label} name #{rank}"
        if in_focus
        else f"{name} — outside the current focus list"
    )
    summary_parts = []
    if in_focus:
        summary_parts.append(f"{name} is ranked #{rank} in the current {label} focus list with a score of {_fmt_num(score, 3)}.")
    else:
        summary_parts.append(f"{name} is not in the current {label} focus list.")
    if other:
        summary_parts.append(f"It also appears in {_join_names(other)}.")
    if quote:
        summary_parts.append(
            f"The last close was {_fmt_num(quote.get('close'), 2)} as of {quote.get('as_of')}; "
            f"the 21-day move is {_fmt_pct(quote.get('change_21d'))} and 30-day volatility is "
            f"{_fmt_pct(quote.get('realized_vol_30d'))}."
        )
        if from_high is not None:
            summary_parts.append(f"It is {abs(from_high):.1%} below its 52-week high.")
    notes = []
    if quote:
        notes.append({
            "label": "Price and risk",
            "text": (
                f"Last close {_fmt_num(quote.get('close'), 2)} as of {quote.get('as_of')}; "
                f"1d {_fmt_pct(quote.get('change_1d'))}, 5d {_fmt_pct(quote.get('change_5d'))}, "
                f"21d {_fmt_pct(quote.get('change_21d'))}; 30d realized volatility "
                f"{_fmt_pct(quote.get('realized_vol_30d'))} annualized; 52-week range "
                f"{_fmt_num(quote.get('low_52w'), 2)}–{_fmt_num(quote.get('high_52w'), 2)}."
            ),
        })
    fundamentals_text = (
        f"{sector}. Latest annual revenue {_money_b(fundamentals.get('revenue'))}, "
        f"net income {_money_b(fundamentals.get('net_income'))}, period ending {fundamentals.get('period_end')} "
        f"(filed {fundamentals.get('filed')})."
        if fundamentals.get("available") else
        f"{sector}. Annual fundamentals are not cached for this ticker."
    )
    if pe is not None:
        fundamentals_text += f" Trailing P/E {_fmt_num(pe, 2)}."
    notes.append({"label": "Company", "text": fundamentals_text})
    valuation_parts = []
    if profile:
        if profile.get("market_cap") is not None:
            valuation_parts.append(f"Market cap {_fmt_market_cap(profile.get('market_cap'))}")
        if profile.get("pe_ratio") is not None:
            valuation_parts.append(f"trailing P/E {_fmt_num(profile.get('pe_ratio'), 2)}")
        if profile.get("forward_pe") is not None:
            valuation_parts.append(f"forward P/E {_fmt_num(profile.get('forward_pe'), 2)}")
    if valuation_parts:
        notes.append({"label": "Valuation", "text": "; ".join(valuation_parts) + "."})
    if quote and high and low and from_high is not None and from_low is not None:
        notes.append({
            "label": "Range and levels",
            "text": (
                f"The 52-week range is {_fmt_num(low, 2)}–{_fmt_num(high, 2)}. "
                f"The stock is {from_low:.1%} above its low and {abs(from_high):.1%} below its high. "
                f"A close above {_fmt_num(high, 2)} would be a fresh 52-week high; a close below "
                f"{_fmt_num(low, 2)} would mark a new 52-week low."
            ),
        })
        notes.append({
            "label": "What to watch",
            "text": (
                f"The 5-day move is {_fmt_pct(quote.get('change_5d'))} and the 21-day move is "
                f"{_fmt_pct(quote.get('change_21d'))}, with 30-day volatility at "
                f"{_fmt_pct(quote.get('realized_vol_30d'))}. The 52-week high and low are the "
                "clean levels to watch for a breakout or a breakdown."
            ),
        })
    momentum_text = (
        f"{name} is "
        + (f"in the current {label} focus list at #{rank}, with a relative-strength score of {_fmt_num(score, 3)}." if in_focus
           else "outside the current focus list.")
        + (f" It also appears in {_join_names(other)}." if other else "")
    )
    notes.append({"label": "Momentum", "text": momentum_text})
    notes.append({"label": "Risk profile", "text": _profile_note(profile_key)})
    notes.append({
        "label": "Method fit",
        "text": f"{method_context['method']} · {state_label} · current leg: {label}.",
    })
    notes.append({"label": "Reasons to be optimistic", "text": " ".join(optimistic[:3])})
    notes.append({"label": "Reasons to be skeptical", "text": " ".join(skeptical[:3])})
    metrics = [
        {"label": "Method profile", "value": method_context["profile"]},
        {"label": "Current leg", "value": label},
        {"label": "Method state", "value": state_label},
        {"label": "Focus rank", "value": f"#{rank}" if rank else "Not in list"},
    ]
    if quote:
        metrics.extend([
            {"label": "5-day move", "value": _fmt_pct(quote.get("change_5d"))},
            {"label": "21-day move", "value": _fmt_pct(quote.get("change_21d"))},
            {"label": "30-day volatility", "value": f"{_fmt_pct(quote.get('realized_vol_30d'))} annualized"},
            {"label": "From 52-week high", "value": _fmt_pct(from_high) if from_high is not None else "—"},
            {"label": "Trailing P/E", "value": _fmt_num(pe, 2) if pe is not None else "—"},
            {"label": "Market cap", "value": _fmt_market_cap((profile or {}).get("market_cap"))},
        ])
    return {
        "topic": "stock",
        "ticker": name,
        "profile": profile_key,
        "as_of": (quote or {}).get("as_of") or data.get("method_inputs_as_of"),
        "headline": headline,
        "summary": " ".join(summary_parts),
        "candidates": [],
        "pick": {
            "ticker": name,
            "label": "Stock under review",
            "reason": (
                f"Ranked #{rank} in the current {label} focus list." if in_focus
                else "Not in the current focus list."
            ),
        },
        "metrics": metrics,
        "notes": notes,
        "optimistic": optimistic[:4],
        "skeptical": skeptical[:4],
        "method_context": method_context,
        "caveat": (
            "This is a data-grounded research view, not investment advice. It reports cached "
            "market data and the current focus list; it does not forecast the stock."
        ),
        "sources": ["focus list snapshot", "market quotes", "company profiles", "SEC annual fundamentals"],
    }


def _research_universe(scope: str | None, risk: str | None = None) -> dict:
    data, profile_key, state, current_leg, leg_data = _focus_context(risk)
    scope_key = (scope or "current").lower()
    if scope_key not in {"current", "momentum", "peer", "rebound", "demo"}:
        scope_key = "current"
    if scope_key == "demo":
        names = list(DEMO_UNIVERSE)
        scores = {}
        label = "Full universe · 100 names"
        as_of = None
    else:
        leg = current_leg if scope_key == "current" else scope_key
        names, scores = _focus_names(data, leg)
        label = "Current focus list" if scope_key == "current" else FOCUS_LABELS.get(leg, leg)
        as_of = (data.get(leg) or {}).get("as_of")
    available = set(known_tickers())
    names = [name for name in names if name in available]
    if not names:
        raise HTTPException(status_code=503, detail="no cached names for this view")
    quote_payload = api_market_quotes(",".join(names))
    quotes = {item.get("ticker"): item for item in (quote_payload.get("quotes") or []) if item.get("ticker")}
    try:
        profiles_payload = api_market_profiles(",".join(names))
        profiles = {item.get("ticker"): item for item in (profiles_payload.get("profiles") or []) if item.get("ticker")}
    except Exception:
        profiles = {}
    rows = []
    for name in names:
        quote = quotes.get(name) or {}
        profile = profiles.get(name) or {}
        rows.append({
            "ticker": name,
            "sector": profile.get("sector") or "—",
            "change_21d": quote.get("change_21d"),
            "vol": quote.get("realized_vol_30d"),
            "score": scores.get(name),
            "as_of": quote.get("as_of"),
        })
    valid = [row for row in rows if row["change_21d"] is not None]
    average = sum(row["change_21d"] for row in valid) / len(valid) if valid else None
    breadth = sum(1 for row in valid if row["change_21d"] > 0) / len(valid) if valid else None
    volumes = [row["vol"] for row in valid if row["vol"] is not None]
    average_vol = sum(volumes) / len(volumes) if volumes else None
    by_change = sorted(valid, key=lambda row: row["change_21d"], reverse=True)
    top = by_change[:3]
    bottom = by_change[-3:]
    sectors: dict[str, list[float]] = {}
    for row in valid:
        sectors.setdefault(row["sector"], []).append(row["change_21d"])
    sector_rows = sorted(
        ({"sector": sector, "mean": sum(values) / len(values), "count": len(values)} for sector, values in sectors.items()),
        key=lambda row: row["mean"],
        reverse=True,
    )
    ordered = sorted(
        rows,
        key=lambda row: (row["score"] if row["score"] is not None else row["change_21d"] or 0),
        reverse=True,
    )
    candidates = [
        {
            "ticker": row["ticker"],
            "score": row["score"],
            "tags": [
                row["sector"],
                f"21d {_fmt_pct(row['change_21d'])}" if row["change_21d"] is not None else "21d —",
                f"30d vol {_fmt_pct(row['vol'])}" if row["vol"] is not None else "30d vol —",
            ],
        }
        for row in ordered[:12]
    ]
    top_names = [row["ticker"] for row in top]
    bottom_names = [row["ticker"] for row in bottom]
    headline = (
        f"{label}: {breadth:.0%} positive over 21 sessions"
        if breadth is not None else f"{label}: {len(rows)} names"
    )
    summary_parts = [
        f"{label} as of {as_of or (quote_payload.get('as_of'))}: {len(rows)} cached names.",
    ]
    if valid:
        summary_parts.append(
            f"Breadth {breadth:.0%} positive over 21 sessions, average {_fmt_pct(average)}, "
            f"average 30d volatility {_fmt_pct(average_vol)}."
        )
        summary_parts.append(
            f"Leaders: {_join_names(top_names)}. Laggards: {_join_names(bottom_names)}."
        )
    if sector_rows:
        summary_parts.append(
            f"Strongest sector: {sector_rows[0]['sector']} ({_fmt_pct(sector_rows[0]['mean'])} average, "
            f"{sector_rows[0]['count']} names)."
        )
    notes = []
    if valid:
        notes.append({
            "label": "Breadth",
            "text": (
                f"{sum(1 for row in valid if row['change_21d'] > 0)} of {len(valid)} names are positive over "
                f"21 sessions; average {_fmt_pct(average)}, median "
                f"{_fmt_pct(sorted(row['change_21d'] for row in valid)[len(valid) // 2])}."
            ),
        })
        notes.append({
            "label": "Sector tape",
            "text": "Best: " + ", ".join(f"{row['sector']} {_fmt_pct(row['mean'])}" for row in sector_rows[:3])
                    + ". Worst: " + ", ".join(f"{row['sector']} {_fmt_pct(row['mean'])}" for row in sector_rows[-3:]) + ".",
        })
        notes.append({
            "label": "Risk",
            "text": (
                f"Average 30d realized volatility is {_fmt_pct(average_vol)}. "
                f"Highest-vol names: {_join_names([row['ticker'] for row in sorted(valid, key=lambda row: row['vol'] or 0, reverse=True)[:3]])}."
            ),
        })
    notes.append({
        "label": "Focus list",
        "text": f"This view is the {label.lower()}." ,
    })
    return {
        "topic": "universe",
        "scope": scope_key,
        "profile": profile_key,
        "as_of": as_of or quote_payload.get("as_of"),
        "headline": headline,
        "summary": " ".join(summary_parts),
        "candidates": candidates,
        "pick": (
            {
                "ticker": candidates[0]["ticker"],
                "label": "Top name in this view",
                "reason": "Highest-ranked name in the selected view.",
            }
            if candidates else None
        ),
        "notes": notes,
        "caveat": (
            "This is a data-grounded research view, not investment advice. It reports the selected "
            "universe and recent momentum; it does not forecast returns."
        ),
        "sources": ["focus list snapshot", "market quotes", "company profiles", "sectors"],
    }


def _research_llm_enabled(requested: bool | None) -> bool:
    if requested is not None:
        return requested
    return os.environ.get("RESEARCH_LLM_ENABLED", "").strip().lower() in {"1", "true", "yes"}


def _research_llm_rewrite(topic: str, payload: dict) -> tuple[str | None, str | None]:
    """Optionally rewrite a research payload with a small hosted model."""
    api_key = os.environ.get("RESEARCH_LLM_API_KEY") or os.environ.get("AI_GATEWAY_API_KEY")
    if not api_key or api_key.strip().lower() in {"placeholder", "changeme", "your-key-here"} or set(api_key.strip()) == {"*"}:
        return None, "AI_GATEWAY_API_KEY is not a real key. Create a Vercel AI Gateway key and put it in .env.local, then restart the server."
    model = os.environ.get("RESEARCH_LLM_MODEL", "openai/gpt-oss-20b")
    base_url = os.environ.get("RESEARCH_LLM_BASE_URL", "https://ai-gateway.vercel.sh/v1").rstrip("/")
    system = (
        "You explain quantitative investing research to a non-expert. Use only facts in the "
        "supplied JSON. Do not invent or change numbers. Begin with the most useful numbers. "
        "Use plain English, avoid jargon, and define any unavoidable technical term in a short "
        "clause. Keep the answer under 180 words. Do not use Markdown, asterisks, headings, or "
        "bullet symbols. Return plain prose only."
    )
    if payload.get("optimistic") and payload.get("skeptical"):
        system += (
            " The JSON contains optimistic and skeptical reason arrays and a method_context: use "
            "at least two reasons from each array, and explain how the view ties to the current "
            "method using method_context.overview. Favor the method's overarching idea over "
            "parameter mechanics; do not list margin or vol-target values unless essential. Mention "
            "the active profile only; do not imply both risk-control and return-max are active. Do "
            "not add method rules or facts that are not in the JSON."
        )
    user = f"Research topic: {topic}\nResearch JSON:\n{json.dumps(payload, ensure_ascii=False, default=str)}"
    request_body = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0.2,
        "max_tokens": 650,
    }
    # GPT-OSS on Groq spends completion tokens on reasoning first; keep that
    # short so the plain-English answer is actually returned.
    if model.startswith("openai/gpt-oss"):
        request_body["reasoning_effort"] = "low"
    body = json.dumps(request_body).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "capstone-demo",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        if exc.code == 401:
            return None, "authentication failed; check AI_GATEWAY_API_KEY or RESEARCH_LLM_API_KEY."
        if exc.code == 403 and "credit card" in detail.lower():
            return None, (
                "Vercel AI Gateway requires a credit card on file to use free credit. "
                "Add one in Vercel, or point RESEARCH_LLM_BASE_URL/RESEARCH_LLM_API_KEY "
                "at another OpenAI-compatible provider."
            )
        if exc.code == 403:
            return None, "the model provider refused the request (403). Check the API key and provider settings."
        return None, f"model request failed ({exc.code}): {detail[:180]}"
    except Exception as exc:
        return None, f"model request failed: {exc}"
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return None, "model response did not contain text"
    text = str(content).strip()
    return (text or None), None


@app.get("/api/research/{topic}")
def api_research(
    topic: str,
    tickers: str | None = None,
    weights: str | None = None,
    risk: str | None = None,
    ticker: str | None = None,
    scope: str | None = None,
    name: str | None = None,
    value: float | None = None,
    llm: bool | None = None,
) -> dict:
    """Grounded research narrative built from the repo's model outputs."""
    topic = topic.lower()
    if topic == "buy":
        result = _research_buy(risk)
    elif topic == "sell":
        result = _research_sell(tickers, risk, weights)
    elif topic == "risk":
        result = _research_portfolio_risk(tickers, risk, weights)
    elif topic == "sell-impact":
        result = _research_sell_impact(ticker, tickers, risk, weights)
    elif topic == "compare":
        result = _research_compare(tickers, risk)
    elif topic == "sizing":
        result = _research_sizing(tickers, risk, value)
    elif topic == "market":
        result = _research_market(risk)
    elif topic == "sector":
        result = _research_sector(name, risk)
    elif topic == "fear":
        result = _research_fear(risk)
    elif topic == "outlook":
        result = _research_outlook(risk)
    elif topic == "stock":
        result = _research_stock(ticker, risk)
    elif topic == "universe":
        result = _research_universe(scope, risk)
    else:
        raise HTTPException(status_code=404, detail="unknown research topic")

    if _research_llm_enabled(llm):
        text, error = _research_llm_rewrite(topic, result)
        if text:
            result["llm_text"] = text
            result["llm_model"] = os.environ.get("RESEARCH_LLM_MODEL", "openai/gpt-oss-20b")
        elif error:
            result["llm_error"] = error
    return result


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


@app.get("/api/method-current")
def api_method_current() -> dict:
    return _demo_json(
        "method_current.json",
        "method_current.json missing; run `make method-current`",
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
