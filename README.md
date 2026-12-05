# Magma research workbench

Magma is a research workbench for testing a timing-plus-stock-selection method on point-in-time market data. It is a research prototype, **not investment advice**, and it never places trades.

## What is novel

The novelty is in the method construction and evaluation, not in inventing lead-lag analysis.

- **Timing first.** GSB-2 cross-asset stress timing decides when the method is in cash-like waiting mode and when it enters a stock basket.
- **Event sleeve.** During GSB-2 windows it holds a rebound basket: 84-session reversal plus drawdown from the high, restricted to names above their 20-day average.
- **Downside-conditioned lead-lag gap filler.** Outside GSB-2 windows it ranks a stock by the recent 21-session returns of the leaders that point to it. The graph is directed, lagged 1–3 days, estimated only on leader down days, filtered by t-stat and one-way direction, and sparsified to the top 3 leaders per follower.
- **Sleeve switch.** Gap dates hold either peer lead-lag or risk-adjusted momentum, whichever is stronger on trailing two-period returns.
- **Risk control vs return max.** Risk control adds a 0.5% switch margin and an 18% volatility target with no leverage. Return max removes both.
- **Honest evaluation.** Point-in-time membership, transaction costs, delisting-loss overlays, multiple-testing checks, placebos, cross-cohort replication, and append-only forward ledgers are part of the project.

Basic lead-lag, downside correlation, momentum, and PageRank are not new. The specific combination above — plus the tie/liquidity artifact catch — is the contribution.

## What is in this repo

There are two separate runnable surfaces.

| Path | What it is |
|---|---|
| `backend/` | FastAPI research dashboard and portfolio workspace. This is the main app. |
| `app/`, `components/`, `lib/` | Separate Next.js research chat with auth and AI SDK routing. |
| `data/demo/` | Generated reports, ledgers, and JSON files the app reads. |
| `data/panel/` | Point-in-time adjusted-price and membership panel. |
| `docs/figures/` | Poster and report figures. |
| `backend/*.md` | Protocols, caveats, and regeneration notes. |

Important backend files:

- `backend/market_graph.py` — GSB-2 timing and absorption-ratio logic.
- `backend/lead_lag_search.py`, `graph_variants.py` — directed lead-lag graph and score construction.
- `backend/peer_tertiary.py`, `method_menu.py`, `method_current.py` — sleeve tests and current method state.
- `backend/buy_screener.py` — GSB-2 buy window and rebound sleeve.
- `backend/portfolio.html`, `dashboard.html`, `lead_lag.html` — the rendered interfaces.

## Quick start: research dashboard

Requires Python and the packaged demo data.

```bash
python3 -m venv venv
venv/bin/pip install -r backend/requirements.txt
make demo
```

Open <http://127.0.0.1:8000>.

Useful pages:

- `/` — research dashboard
- `/portfolio` — Magma portfolio workspace
- `/lead-lag` — interactive lead-lag explorer

If the generated reports already exist, `make serve` starts the app without rebuilding.

## Quick start: chat app

The Next.js chat is separate from the research dashboard.

```bash
cp .env.example .env
pnpm install
pnpm dev
```

Open <http://127.0.0.1:3000>.

## Refresh data

Standard refresh:

```bash
make refresh
```

This updates prices, the panel, the demo universe, reports, forward ledgers, and method output.

If the **method routing itself** must be current, the peer cache also has to be rebuilt. See `backend/README.md` for the full chain. In short:

```bash
make lead-lag-peer-robust
make peer-compare
make peer-tertiary-rebuild
make method-menu
make method-current
```

Run refreshes after market close. Restart the server afterwards so in-process caches are cleared.

## What is and is not validated

- **Strongest claim:** GSB-2 timing has the best retrospective evidence, but only a small number of independent stress episodes exist.
- **Stock sleeves:** candidate expressions, not validated alpha. The peer-versus-momentum edge is weak and sensitive to configuration.
- **Clean test:** the append-only forward ledgers. Historical holdouts have already been inspected, so they are not pristine blind tests.
- **No execution modeling:** no brokerage, taxes, market impact, or live trading.

The dashboard and the reports in `data/demo/` show the evidence, including the negative results.

## Optional hosted-model rewrite

The research text is deterministic by default. A hosted model can add a plain-English explanation without generating the picks.

```bash
RESEARCH_LLM_ENABLED=1
RESEARCH_LLM_MODEL=openai/gpt-oss-20b
RESEARCH_LLM_BASE_URL=https://ai-gateway.vercel.sh/v1
# uses AI_GATEWAY_API_KEY, or set RESEARCH_LLM_API_KEY
```

If the key or model call fails, the deterministic research text still renders.

## Where to read more

- `backend/README.md` — API endpoints, data regeneration, and detailed caveats.
- `POSTER.md` — condensed poster summary.
- `backend/BUY_SCREENER_PROTOCOL.md` — rebound and buy-window rules.
- `backend/GRAPH_BUY_PROTOCOL_V2.md` — GSB-2 timing protocol.
- `backend/SANDBOX_PROTOCOL.md` — multiple-testing and promotion gate.
- `docs/figures/README.md` — figure notes.
