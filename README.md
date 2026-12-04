# Magma research workbench

This repo contains two runnable surfaces:

- **FastAPI research dashboard + portfolio** (`backend/`): a self-contained
  dashboard at `/`, the Magma portfolio workspace at `/portfolio`, and the
  interactive lead-lag explorer at `/lead-lag`. This is the app described by
  most of this README.
- **Next.js research chat** (`app/`, `components/`, `lib/`): a separate chat UI
  with auth, persisted conversations, artifacts, and AI SDK model routing. It
  runs on port 3000 and needs the environment values in `.env.example`.

The research dashboard needs only Python and the packaged demo data:

```bash
python3 -m venv venv
venv/bin/pip install -r backend/requirements.txt
make universe100   # optional: rebuild the packaged 100-name demo snapshot
make demo-assets   # optional: precompute leaderboard snapshots + rank history
make demo          # build if needed, then serve on :8000
```

To run the chat app separately:

```bash
cp .env.example .env
pnpm install
pnpm dev
```

Rebuild the shared point-in-time market panel when source data is refreshed:

```bash
make pit-universe  # quarterly historical S&P 500 membership (network if uncached)
make prices        # adjusted Yahoo prices; refreshes stale verified cache tails
make panel         # legacy files + canonical adjusted-price / membership / exit panel
make features      # regenerate PIT features and labels from the shared panel
```

Rebuild dependent demo inputs/reports (`make universe100`, `make demo-assets`,
`make delisting`, etc.) after refreshing the panel; existing generated reports
are snapshots and are not rewritten automatically.

Open <http://127.0.0.1:8000>. The new interactive downside lead-lag explorer is
at <http://127.0.0.1:8000/lead-lag> (drag nodes, hover to isolate, click for
scores, scrub/play the quarterly timeline). The main page starts with a
validation warning, then shows the 100-name PageRank leaderboard, an SVG
lead-lag network (top 30),
monthly rank movers, graph+classic research candidates, the graph-feature
ablation, a causal-resilience beta panel, a future-link beta panel, a
diffusion beta panel, walk-forward baselines, and the architecture/roadmap
panel. The panel includes a method map: causal resilience, future link, and
diffusion are all in beta. The table has search, role/sector filters, sorting,
one-month rank change, row click/keyboard focus, and CSV export. See
[`backend/README.md`](backend/README.md) for endpoints, data regeneration, and
caveats.
The Magma portfolio workspace is available at
<http://127.0.0.1:8000/portfolio>; it uses cached quote/history and research
APIs, with simulated holdings stored in the browser only. The portfolio chart
starts at the selected range's portfolio value, uses current share counts, and
excludes mid-range cash additions so the line does not jump when a holding is
bought. Hovering shows the dollar value and percent change from the start of
the range. The Today range uses one-minute intraday bars, and the 1w range uses
15-minute intraday bars, so neither is limited to a handful of daily closes.
Individual stock charts use the same range selector and hover formatting.
The holdings editor suggests and validates against the current S&P 500
membership that has cached prices, so every listed ticker is inside the traded
universe.

### Optional hosted-model rewrite

The portfolio research text is generated deterministically by default. Tick
**Use small hosted model** in the research panel or on the Profile page, or send
`llm=1` to `/api/research/{topic}`, to add a plain-English model layer. Configure
it with:

```bash
RESEARCH_LLM_ENABLED=1
RESEARCH_LLM_MODEL=openai/gpt-oss-20b
RESEARCH_LLM_BASE_URL=https://ai-gateway.vercel.sh/v1
# uses AI_GATEWAY_API_KEY, or set RESEARCH_LLM_API_KEY
```

If the key or model call fails, the deterministic research text still renders
and the panel shows a short model error.

For the long-only recommendation gate:

```bash
make recommend   # top-20 monthly vs equal-weight; writes data/demo/recommendations.*
make ablation    # baseline vs classic+graph vs graph-only on the 100-name demo
make resilience  # market-shock exposure beta; writes data/demo/resilience.*
make future-link # retention + formation link models; writes data/demo/future_link.*
make diffusion   # 20 shock scenarios → directed cascade; writes data/demo/diffusion.*
make heads-eval  # 3-head return/risk ablation + chart in .local/heads_ablation.png
make heads-eval-expanded # broader 3-head test, ablation combinations + weight grid/charts
make heads-eval-pit # dynamic point-in-time universe + long-only return paths + tests
make heads-eval-pit-wide # 200-name PIT robustness check + simple baselines
make heads-forward # locked prospective scores; refresh prices/panel first
make sandbox-run  # score pre-registered momentum-residual variants (sandbox only)
make sandbox-eval # apply the frozen split / factor-alpha / deflated-Sharpe gate
make delisting   # total-loss-on-death overlay for unpriceable index members
make graph-buy   # cross-asset graph stress -> medium-term buy signal; writes data/demo/market_graph_buy.*
make buy-screener # timing state + balanced/barbell/risk-on stock lists; writes data/demo/buy_screener.*
make method-menu # production methods + baselines vs SPY; writes data/demo/method_menu.json
make method-current # current switch state and leg picks; writes data/demo/method_current.json
make timed-stock # GSB-2 timing + PageRank stock basket; writes data/demo/timed_stock_signal.*
make timed-spread # training-free 126-session PageRank long-short spread + ledger
make timed-spread-check # fast ledger/current-state check
make novel-gap   # 25 stock + 8 timing novel candidates and GSB gap-filler pairings
make coskew-compare # coskew gap filler vs the existing GSB-2 rebound method
make coskew-forward # append-only prospective ledger for the combined method
make lead-lag-redefine # corrected leader/lagger definitions after the tie artifact
make lead-lag-peer-robust # config robustness for the surviving lead-lag signal
make peer-compare # peer-momentum gap filler vs the existing GSB-2 method
make peer-conditional # when peer wins, and tertiary allocation tests
make peer-tertiary # $10k tests of dispersion, secondary-rebound, calm-momentum sleeves
make peer-forward # append-only prospective ledger for the peer-momentum gap filler
make peer-replay # walk-forward replay from 2026-10-09 (sanity check, not validation)
make lead-lag-explorer # quarterly snapshots for the interactive /lead-lag page
make forward-update # refresh prices/panel/GSB data and update both forward ledgers
```

To refresh the dashboard with current market data, run `make refresh`. It
refreshes prices, the panel, the 100-name universe, demo assets, the GSB-2
reports, the method menu/current state, and the forward tracker. For the forward
test specifically, run `make forward-update`; it refreshes prices, the panel,
the GSB cross-asset data, both forward ledgers, the competitive audit, and
`data/demo/forward_tracker.json`. Reload the dashboard after either command
finishes; the API reads the regenerated JSON files on each request. The forward
tracker keeps tracking the first open paper basket until it settles; later
weekly snapshots remain in the append-only ledger rather than replacing the live
line.

Canonical-v2 read: the 592-priceable-name top-20 portfolio still fails the
buy-list gate—**5.20% annual / 0.20 Sharpe** versus **7.20% / 0.47** for the
adjusted equal-weight benchmark. The refreshed 100-name graph ablation also
does not support adding graph features to the classic ranker (Sharpe **0.95**
vs **1.26** for classic-only and **1.89** for equal-weight). Reports are in
`data/demo/recommendations.md` and `data/demo/ablation.md`; these are research
screens, not validated buy lists.

The v2 total-loss sensitivity panel covers **821 canonical security IDs**, 592
with prices. It charges 219 unpriceable exits as total losses, flags 10 current
unpriceable names and 5 partial-history names, and estimates a **−5.59%** annual
equal-weight drag. This is an explicit missing-data assumption, not recovered
delisting prices; see `data/demo/delisting.md`.

The future-link formation model still beats its Adamic-Adar baseline (AUC
`0.588` vs `0.514`, precision@E `7.4%` vs `1.9%`), while retention does not
beat current-edge strength. The 100-name graph forecasts 204 edges from 195
(93 kept, 111 new, 102 dropped); this is topology context, not a buy list.
Diffusion uses 20 shock scenarios; direct/diffused SNR correlation is `+0.69`.

The refreshed three-head report (`data/demo/head_ablation.md`) has 41 folds:
future link is the best single return head (IC `+0.012`, t `+0.73`, Sharpe
`+0.61`), while dropping resilience gives a `+0.88%` top-bottom spread
(Sharpe `+1.16`). The method-map blend is `−0.03%` (Sharpe `−0.03`). These
return signals are weak; resilience remains a risk proxy, not identified causal
effect.

The dynamic point-in-time report (`data/demo/head_pit_eval.md`, 146 monthly
folds, 2014-08-01 → 2026-09-11) is organized around actual long-only returns
rather than only the long-short spread. On the 100-name cohort, equal-weight
returned `+14.77%` CAGR at `0.92` Sharpe; the future-link top-20 basket returned
`+19.59%` gross and `+17.39%` net of 10 bps (`0.97` Sharpe), a `+0.21%/mo` net
excess (one-sided p `0.068`). The expected-PageRank variant reached `+18.45%`
net CAGR (`1.03` Sharpe, p `0.022`), but it does not beat momentum head-to-head
(p `0.307`) and the edge vanishes on the 200-name cohort (`−0.13%/mo`, p `0.805`).
The buffer-10 variant is consistent with the 100-name base. Treat future link
as a weak, cohort-sensitive return signal, not a durable edge.

A paired timing/stock candidate is in `data/demo/timed_stock_signal.md`
(`make timed-stock`): when GSB-2 fires, buy the top-20 PageRank names from the
point-in-time 200-name universe and hold 21 sessions. It has 35 signals in six
independent episodes: `+1.59%/mo` versus SPY at the event level (episode
t `1.95`) and `+0.76%/mo` versus equal-weight. Development and validation are
positive (`+1.78%`, `+2.38%`), but the five-signal 2025 holdout is `−0.39%`
versus SPY, so it fails the frozen gate. Treat it as a forward-test candidate,
not a validated stock signal; the append-only ledger is open.

The integrated screener is `make buy-screener`
(`data/demo/buy_screener.md`): it reports the GSB-2 timing state, then a
point-in-time stock list. `rebound` is the tactical 21-session default: the
top-10 most beaten-down liquid names that have reclaimed their 20-day average,
selected by 84-session reversal and 84-session drawdown from the high. On the
35 historical signals it was positive in all three splits, `+2.7%` per 21
sessions versus equal-weight and `+3.6%` versus SPY; 63% of its individual
names beat equal-weight and 66% beat SPY over the full sample. The 2024–2026
holdout per-name hit is 56% versus equal-weight and 54% versus SPY, so the
improvement is smaller but still above a coin flip. Its cross-sectional IC is
`+0.15` on signal dates versus about `+0.02` unconditionally, so the reversal
effect is event-conditional rather than a permanent factor. It survives every
leave-one-episode-out check, every beta quintile, and is spread across about
6–7 PIT sector exposures. A secondary, more active timing (VIX ≥ 25 instead of
30) raises entries from 35 to 53 in 7 episodes and still earns `+2.76%` per 21
sessions versus SPY (episode t `4.69`); with a 21-day de-dup it is 32
independent entries at `+2.07%` (t `5.73`). It has its own ledger and is not
pooled with the primary. Longer PageRank windows, leader-rebound graph
propagation, sector ETF momentum, and residual/sector-neutral reversal were
also tested; none beat the simple 84-session reversal. The other modes are
deployment expressions:
`balanced` (top-20 PageRank, beta ~1.0), `barbell` (50% PageRank + 50%
high-beta, beta ~1.37), and `risk_on` (top-20 trailing beta, beta ~1.73). The
barbell was positive versus SPY in all nine split×horizon cells at 252
sessions, with a `−41%` worst drawdown, but it is a beta expression, not
market-neutral alpha. The timing leg is the validated part; every stock list is
a candidate, not a validated alpha. The screener writes an append-only forward
ledger and the current state is `no_signal` (watchlists only). See
[`backend/BUY_SCREENER_PROTOCOL.md`](backend/BUY_SCREENER_PROTOCOL.md).

The training-free 126-session PageRank spread is `make timed-spread` (full run)
or `make timed-spread-check` (fast ledger check). At a GSB-2 signal it longs the
top 50 PageRank names and shorts the bottom 50 from the point-in-time 200-name
universe, holding 126 sessions. It has 35 signals in six episodes: mean spread
`+2.00%` (event t `3.30`; episode t `2.67`, 83% of episodes positive), beta
`0.09`, and net `+1.60%` after 20 bps. Splits are `+2.09%`, `+2.29%`, `+1.19%`.
The long leg alone returned `+10.14%` vs SPY `+8.87%`; much of the spread is
short-leg underperformance. Episode-level inference gives a mean spread of
`+1.40%` (95% interval `+0.45%` to `+2.29%`; one-sided t p `0.022`), but the
sign test is `5/6` (p `0.109`) and the tail-spread placebo gives p `0.085`.
Validation and holdout are one episode each. The **ranking information itself is
statistically significant**: mean rank IC `+0.037` (placebo p `0.009`) and a
within-event rank regression of `+0.24%` per 10 PageRank percentiles
(episode-clustered t `3.46`, p `0.0003`). In the direct PageRank-vs-momentum
horse race, PageRank is `+0.23%` per 10 percentiles (event t `3.35`, p `0.0004`)
while momentum is `−0.26%` (t `−0.88`, p `0.811`). The defensible claim is that
PageRank has cross-sectional return information incremental to momentum; the
top/bottom-50 tail spread remains a candidate, not a validated long-only buy
list. The short leg is not assumed implementable. The append-only ledger is
`data/demo/timed_stock_spread_forward.json`; details in
`backend/TIMED_SPREAD_PIPELINE.md` and `data/demo/timed_stock_spread.md`.

The pre-registered sandbox (`make sandbox-run && make sandbox-eval`) makes that
warning concrete: on the 2024–2026 holdout, both future-link variants trail
momentum by `−0.55%` to `−0.61%/mo` and fail every promotion check. The
full-sample edge is concentrated in 2014–2021. A 27-variant signal search
(`make method-search`) also failed: the best development/validation blend
reversed to `−0.73%/mo` versus momentum on the holdout, and no candidate had
positive holdout incremental excess. The frozen protocol and results are in
`backend/SANDBOX_PROTOCOL.md`, `data/demo/sandbox_eval.md`, and
`data/demo/method_search.md`.

A v2 experiment (`make future-link-v2`, branch `future-link-exp`) predicts
continuous edge weights and feeds graph-derived node features into a direct
walk-forward return model. It also fails the gate: edge-weight PageRank trails
momentum by 0.83–0.93%/mo on the holdout; the direct ridge is +0.45%/mo
(p 0.047) but has negative validation and no style-neutral alpha. A
dollar-neutral long-short of the direct ridge is +2.03%/mo on the holdout but
turns to −0.18%/mo after beta hedging; sector-demeaning leaves the holdout
positive but development/validation near zero. Design and option ledger:
[`backend/FUTURE_LINK_V2.md`](backend/FUTURE_LINK_V2.md).

A different graph gives the strongest medium-term **buy** signal found in this
project so far. `make graph-buy` builds a 15-node cross-asset graph (SPY plus
nine sector ETFs, high-yield and investment-grade credit, Treasuries, gold and
the dollar), computes the absorption ratio of its trailing 126-session
correlation matrix, and fires when graph stress is in the top decile (or VIX is
at least 30) and SPY has reclaimed its 20-day moving average. On 2007-2026, the
v2 protocol records 62 signals (36 after 21-session de-dup in v1) and a +22.0%
mean 252-session return with a 100% gross hit rate (97.2% after 10 bps entry
cost), versus +12.4% unconditional; the conservative non-overlapping sample is
8 signals, +16.5% mean, 100% hit, t 5.87. The 63-session horizon is weaker
(+5.8% mean, +2.9% excess, interval includes zero). This is a retrospective
deployment signal for cash, not a stand-alone in/out strategy, and the clean
test is the append-only forward ledger. See `data/demo/market_graph_buy_v2.md`
and the frozen protocol in `backend/GRAPH_BUY_PROTOCOL_V2.md`.

A long-history check and 15 pre-registered alternative stress definitions are
in `data/demo/novelty_lab.md` (`make novelty-data && make novelty-lab`). The
production 15-node edge does not carry over cleanly to the 1990–2006 proxy
panels; the simple VIX-only rule is the durable per-signal core, and none of the
15 novel definitions clears the pre-registered gate. The network-topology
variants are largely re-expressions of the absorption ratio. A recent-tranche,
benchmark, factor and capacity audit is in `data/demo/competitive_audit.md`
(`make competitive-audit`). Independent OOS, canonical-factor, reality-check
and improvement tests are in `data/demo/robustness_lab.md`
(`make robustness-lab`). The risk-controlled switch report is in `data/demo/production_v2.md`
(`make production-v2`), and the dashboard method menu (`make method-menu`)
contains the two production methods (risk-controlled and return-max) plus simple
comparison baselines: the original method baseline, peer-only gap, momentum-only
gap, and the 0.5% margin switch without the volatility target. All rows are
unlevered. The dashboard's method-visibility toggles drive both the
growth-of-$10,000 chart and the risk/return drawdown map, which sit side by
side. Formal multiple testing and the top-100 cohort replication are in
`data/demo/v2_multiple_testing.md` (`make v2-multiple-testing`).

The expanded run
is separate: `make heads-eval-expanded` writes
`data/demo/head_ablation_expanded.md` and `.json`, plus a combination chart,
weight-sensitivity heatmap, and CSV under `.local/`. It compares all seven
non-empty head subsets and a 10%-step 3-head weight grid on a wider,
longer-history cohort. Current weights are a comparator, not a presumed
recommendation; the grid is exploratory and must not be used to select weights
without a separate holdout. Point-in-time membership is applied per evaluation
date, but the fixed cohort is selected by current liquidity, so survivorship
and selection bias remain.

The refreshed expanded run covered **150 names and 90 monthly folds**
(`2019-04-04 → 2026-09-11`). Future link + diffusion had a `+0.22%` mean
monthly top-bottom spread (`0.18` Sharpe); the method-map blend was `−0.19%`
(`−0.19` Sharpe). The in-sample grid's best blend was `0.1/0.2/0.7` (R/F/D;
`0.43` Sharpe), not a final allocation. See the report and weight heatmap.

The complete pre-v2 → v2 comparison is in
[`data/demo/v2_reconciliation.md`](data/demo/v2_reconciliation.md); snapshots
of the old reports are preserved in `data/demo/pre_v2_snapshot/`. The comparison
chart is `.local/v2_reconciliation.png`.
For a slide-ready overview, use `.local/v2_slide_summary.png`.

The shared data contract is built by `make panel`: adjusted closes and observed
returns are separate from point-in-time membership and the explicitly imputed
total-loss-on-death sensitivity panel. Ticker aliases are normalized to stable
asset IDs (including same-issuer changes such as FB→META); each canonical panel
build writes a manifest that distinguishes new `auto_adjust=True` downloads
from legacy price caches whose adjustment provenance cannot be verified. After
refreshing the panel, run `make universe100` to refresh the common input used by
the three standalone head screens.

![dashboard](docs/dashboard.png)

---

## Next.js research chat

The chat app lives in `app/`, `components/`, and `lib/`. It is separate from the
FastAPI dashboard and uses Auth.js, Postgres, Vercel Blob, Redis rate limiting,
and the AI Gateway.

```bash
pnpm install
pnpm db:migrate
pnpm dev
```

Set the values in `.env.example` before starting it. Models and provider
routing are configured in `lib/ai/models.ts`. For non-Vercel deployments, set
`AI_GATEWAY_API_KEY`. The GitHub Actions workflow runs the JS lint check and
Playwright E2E tests; the Python tests are run locally with
`venv/bin/python -m unittest discover -s backend -p 'test_*.py'`.
