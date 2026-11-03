# Backend demo

FastAPI service for the PageRank lead-lag research demo.

## Quick start

From the repo root:

```bash
python3 -m venv venv
venv/bin/pip install -r backend/requirements.txt

cd backend
../venv/bin/python build_demo.py        # ~4 min; writes data/demo/backtest.json
../venv/bin/uvicorn app:app --reload    # http://127.0.0.1:8000
```

The same steps from the repository root are `make pit-universe`, `make prices`,
`make panel`, and `make features`. The panel builder retains the old `closes.csv`, `members.csv`,
and `delisted.csv` files for compatibility, and also writes a canonical v2
contract:

- `adjusted_close.csv`, `returns.csv`: observed prices/returns only;
- `membership_all.csv`: quarterly PIT membership expanded to daily rows,
  including names with no usable price file;
- `returns_total_loss.csv`, `returns_imputed.csv`: an explicit sensitivity
  series that holds unpriceable members at 0% and charges -100% at the next
  membership snapshot after exit; imputed values are flagged, not confused with
  market observations;
- `asset_master.csv`, `ticker_aliases.csv`, `exit_events.csv`: identity,
  provenance, and exit status; `manifest.json` records the schema and build.

New Yahoo downloads use `auto_adjust=True` and write a metadata sidecar proving
that setting. Existing cache files remain usable but the manifest labels their
adjustment provenance as unverified rather than claiming it was recorded.
Ticker aliases only join same-issuer symbol changes (e.g. `FB`→`META`); share
classes and acquired companies remain separate assets. Known history gaps at a
rename (e.g. cached BKNG prices begin after the PCLN period) remain visibly
partial in `asset_master.csv`/`exit_events.csv` and their synthetic values are
flagged in `returns_imputed.csv`. Use `venv/bin/python backend/prices.py --force`
to refresh adjusted histories. Run the lightweight transform checks with
`venv/bin/python -m unittest backend.test_market_data`.

`build_demo.py` needs `data/panel/closes.csv` and `data/panel/members.csv`.
If they are missing, rebuild the panel first (network required):

```bash
cd backend
../venv/bin/python universe.py   # quarterly S&P 500 membership snapshots
../venv/bin/python prices.py     # cached daily prices
../venv/bin/python panel.py      # closes + membership mask
../venv/bin/python features.py   # feature panel + labels
```

Skip LambdaRank to make the demo build ~1 minute:

```bash
../venv/bin/python build_demo.py --skip-ranker
```

The 100-name leaderboard uses `data/demo/closes100.csv`. To regenerate it
from `data/raw` and `data/panel`:

```bash
cd ..
make universe100
```

The dashboard loads precomputed `data/demo/leaderboard_1.5.json`,
`leaderboard_2.5.json`, and monthly rank histories. Rebuild them after changing
the universe or graph parameters:

```bash
make demo-assets
```

If the leaderboard assets are missing, `/api/leaderboard` computes on demand
(the first cold graph is under a second for 100 names); `/api/history` returns
503 until the history assets are built.

If `closes100.csv` is missing, the app falls back to the original 10-name set
in `config.py`.

## Endpoints

The Figma-inspired portfolio workspace is served at `/portfolio` (and stock
views at `/portfolio/stock/{ticker}`); the original research dashboard remains
at `/`. Its market widgets use `/api/market/quotes` and
`/api/market/history`. Holdings are simulated and saved in browser localStorage;
this demo has no brokerage or server-side user-account integration.

| Endpoint | What it returns |
|---|---|
| `GET /` | Self-contained dashboard (banner, network, 100-name table, movers, candidates, ablation, resilience, future link, diffusion, backtest) |
| `GET /api/leaderboard` | PageRank scores, lead/follow strength, rank contributors, directed edges |
| `GET /api/history` | Monthly PageRank rank history for the 1.5 or 2.5 graph |
| `GET /api/sectors` | Current GICS sector labels for the demo universe |
| `GET /api/backtest` | Precomputed walk-forward metrics and weekly equity curves |
| `GET /api/recommendations` | 592-name top-N long-only gate and candidates |
| `GET /api/ablation` | 100-name graph-feature ablation and latest model scores |
| `GET /api/resilience` | Causal-resilience beta: market-shock exposure and resilient/fragile names |
| `GET /api/future-link` | Future-link beta: retention/formation validation, predicted graph, Δ PageRank |
| `GET /api/diffusion` | Diffusion beta: 20 shock scenarios, directed cascade, confidence scores |
| `GET /api/delisting` | Total-loss-on-death overlay and unpriceable-member drag |
| `GET /api/architecture` | Built / next / planned status for the shared backbone and three heads |
| `GET /api/health` | Data/artifact availability |
| `GET /api/market/quotes?tickers=AAPL,NVDA` | Cached adjusted close + 1d/5d/21d changes |
| `GET /api/market/history?ticker=AAPL&days=126` | Adjusted close series for the stock detail chart |
| `GET /analyze` | Last close and row count for a ticker list |

Leaderboard query parameters: `tickers` (defaults to the packaged 100-name
demo universe), `window` (default 126), `max_lag` (default 3), `top_k`
(default 3), `margin` (default 0.05), `min_t` (default 2.5). The dashboard
uses `min_t=1.5` for a denser demo graph.

```bash
curl 'http://127.0.0.1:8000/api/leaderboard?tickers=AAPL,MSFT,NVDA&window=252'
curl 'http://127.0.0.1:8000/api/leaderboard?min_t=1.5'
```

## What is actually being shown

- **Leaderboard:** one point-in-time snapshot of the directed lead-lag graph
  over the last `window` trading days. The demo universe is 100 liquid current
  S&P 500 members, packaged in `data/demo/closes100.csv`. Edge convention is
  `A[follower, leader] = lead strength` (see `docs/pagerank.md` §6).
- **Network graph:** the same leaderboard payload rendered as an SVG node-link
  diagram. It shows the top 30 names by PageRank; the table below has all 100.
  Node size is PageRank; node color can be role or current GICS sector; edges
  point from follower to leader. Labels show the top 12 or all 30. Hover or
  click any node to pin its one-hop explanation: top rank contributors, top
  followers, names it follows, model score, and monthly rank history. It is
  drawn in plain SVG/JS with no external charting dependency.
- **Validation banner:** the 592-name top-20 gate and the 100-name graph
  screen are shown together. The banner is deliberately a warning: the
  592-name book fails the buy-list gate, and the graph screen trails
  equal-weight on risk-adjusted terms.
- **Table:** all 100 names with search, role/sector filters, sorting,
  one-month rank change, row click/keyboard focus, and CSV export. The
  `1.5` / `2.5` toggle switches the graph, table, movers, candidates, and
  history together.
- **Rank movers:** current PageRank rank versus the last monthly graph point.
- **Research candidates:** latest graph+classic walk-forward top 20, with
  model rank, current PageRank rank, and a Why link into the graph focus.
- **Graph-feature ablation:** baseline vs classic+graph vs graph-only vs
  equal-weight, with the caveat that this is a short current-universe screen.
- **Causal resilience (beta):** a beta-weighted market-shock node seeds a
  personalized PageRank walk over the reverse lead-lag graph. The mass that
  reaches a stock is its shock exposure; lower exposure is more resilient.
  Shows the most resilient and most fragile names with beta and exposure. This
  is a graph proxy, not identified causal effect.
- **Future link (beta):** walk-forward retention and formation models forecast
  the next monthly lead-lag graph. The dashboard shows the predicted graph's
  edge counts, the names with the largest rising/falling Δ PageRank, the top
  predicted new links, and the current links most at risk. Retention is still
  a persistence problem; the formation model is where structural features add
  value. This is a topology forecast, not a buy list.
- **Diffusion (beta):** the 20 largest cross-sectional shock days in the
  trailing window are propagated over the reverse lead-lag graph (`leader →
  follower`) across `max_lag` hops. Each stock's 20-scenario return
  distribution is summarized into a diffusion confidence score. Shows the
  highest- and lowest-confidence names with mean diffused return.
- **Backtest:** walk-forward, point-in-time, net of 5 bps turnover cost, on
  the 592-name panel. Rows are equal-weight, momentum, random, and LambdaRank.
  The benchmark and strategies include a total-loss-on-death drag for
  unpriceable index exits. This is a separate universe from the 100-name
  leaderboard snapshot.
- **Architecture:** `/api/architecture` drives the built/next/planned panel.
  The shared backbone is done and all three research heads (causal resilience,
  future link, diffusion) are in beta. The panel includes a method map that
  shows the flow for all three heads and the target ensemble.
- **Not shown:** a production PageRank strategy. The PageRank module is a
  snapshot/primitive; the first 100-name graph-feature ablation is below, but
  the full point-in-time 592-name ablation is still the next research step.

## Long-only recommendation check

This is the first product-oriented gate: use the existing walk-forward
LambdaRank scores to hold the top N names equal-weight, monthly, and compare
with the point-in-time equal-weight index.

```bash
cd ..
make recommend

# or tune it
cd backend
../venv/bin/python recommend.py --top 20 --every 21
../venv/bin/python recommend.py --refresh   # recompute cached ranker scores
```

It writes `data/demo/recommendations.json` and `data/demo/recommendations.md`.
The first run trains the ranker (~4 min) and caches daily scores in
`data/demo/ranker_scores.csv` (gitignored, ~38 MB). Later runs reuse the cache.

Current result: the top-20 long-only book has Sharpe `0.39` versus `0.71` for
the adjusted equal-weight index, with a worse max drawdown (`-49.7%` vs
`-34.5%`). Before the delisting drag it was `0.42` Sharpe and `-53.6%` drawdown;
the benchmark drag is `-2.52%` annualized. Mean IC is essentially zero. **The
current ranker does not clear the bar for a buy list.** This is the baseline
the graph features must beat.

## Graph-feature ablation

```bash
cd ..
make ablation

# or tune it
cd backend
../venv/bin/python ablation.py --top 20 --every 21 --min-t 2.5
../venv/bin/python ablation.py --refresh-graph   # rebuild graph features
```

It writes `data/demo/ablation.json` and `data/demo/ablation.md`. The graph
features are monthly PageRank/lead/follow/degree values built from the trailing
126 days and forward-filled. The cache is
`data/demo/graph_features_*.csv` (gitignored, ~12 MB).

Current first-pass result on the 100-name demo, `2023-03-21 → 2026-10-23`:

| Model | Ann | Vol | Sharpe | Max DD | Excess vs EW | Hit | IC |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline (classic) | 25.92% | 25.46% | 1.02 | -28.38% | -3.25% | 54.5% | +0.0051 |
| Classic + graph | 30.56% | 26.20% | 1.17 | -27.73% | +1.39% | 45.5% | +0.0114 |
| Graph only | 26.70% | 17.84% | 1.50 | -21.52% | -2.47% | 47.7% | +0.0060 |
| Equal-weight index | 29.16% | 15.29% | 1.91 | -19.47% | — | — | — |

The graph features improve the classic baseline, but the graph-augmented book
still has higher volatility, a lower Sharpe, a worse drawdown, and a lower hit
rate than equal-weight. Its raw annual excess is positive, which is why the
banner calls out risk-adjusted failure rather than a raw-return failure. The
graph-only book has the best model Sharpe and drawdown, but lower return and a
negative excess return. The sample is short and the 100-name universe is a
current liquidity snapshot, so this is a **screen, not a buy signal**. The next
step is the same ablation on a point-in-time 592-name panel or a PIT top-100
selected at each rebalance.

## Causal-resilience beta

```bash
cd ..
make resilience

# or tune it
cd backend
../venv/bin/python resilience.py --min-t 2.5 --top 10
```

It writes `data/demo/resilience.json` and `data/demo/resilience.md`. The method
is:

1. Build the trailing 126-day lead-lag graph.
2. Create a synthetic market-shock node with edges to stocks weighted by
   positive beta (plus a small uniform baseline so low-beta names are not
   identically zero).
3. Run personalized PageRank from that market node over the **reverse** graph
   (leader → follower), so shock mass flows from market-sensitive names to the
   stocks that follow them.
4. Treat the mass reaching each stock as its **shock exposure**. Lower exposure
   ranks as more resilient.

Current snapshot on the 100-name demo, `2026-10-23`: 196 directed edges and a
beta/exposure correlation of `+0.30`. The most resilient names are COP, MCK,
TMUS, and MA; the most fragile are WDC, ABT, ORCL, and NXPI. ABT is the useful
example: its beta is low, but it sits downstream of fragile leaders, so the
graph moves it up the fragile list. That is the network contribution beyond a
simple beta sort.

This is a **graph proxy, not causal identification**. The lead-lag graph is
correlational, the shock seed is a beta approximation, and there is no
DAG/do-calculus estimate here. Treat it as a research ranking, not a buy list.

## Future-link beta

```bash
cd ..
make future-link

# or tune it
cd backend
../venv/bin/python future_link.py --min-t 2.5 --top 10 --every 21
```

It writes `data/demo/future_link.json` and `data/demo/future_link.md`. The
method is:

1. Build the trailing 126-day lead-lag graph at monthly anchors.
2. Label two walk-forward tasks between consecutive snapshots:
   **retention** (which current edges survive) and **formation** (which
   currently absent pairs become edges).
3. Fit L2 logistic models on structural features: current lead strength,
   persistence over recent snapshots, degrees, common-leader/follower
   overlap, Adamic-Adar, two-hop paths, and PageRank.
4. Train on all observed transitions and select the next graph with the
   historical median retention/formation counts, keeping `top_k` leaders per
   follower.
5. Δ PageRank = PageRank(predicted graph) − PageRank(current graph), with both
   graphs treated as unweighted topologies.

Current result on the 100-name demo, `2026-10-23`, 55 monthly snapshots and 54
transitions:

| Task | Metric | Model | Baseline |
|---|---|---:|---:|
| Retention | ROC AUC | 0.680 | 0.698 (current strength) |
| Retention | Precision @ E | 0.597 | 0.613 (current strength) |
| Formation | ROC AUC | 0.589 | 0.513 (Adamic-Adar) |
| Formation | Precision @ E | 0.076 | 0.018 (Adamic-Adar) |

Formation is where the structural model adds value (4.2× the Adamic-Adar
precision). Retention does **not** beat a simple ranking by current edge
strength, so the persistence baseline remains the one to beat. The forecast
graph has 200 edges: 91 kept, 109 new, and 105 dropped. The strongest rising
Δ PageRank names are NOW, ADBE, and KO; the weakest are SCHW, LLY, and SNPS.

This is a **topology forecast, not a validated signal**. Validation windows
overlap by 105 days, so next-month links are highly persistent and the task is
easier than an independent out-of-sample test. The universe is a current
liquidity snapshot and the lead-lag graph is correlational.

## Diffusion beta

```bash
cd ..
make diffusion

# or tune it
cd backend
../venv/bin/python diffusion.py --min-t 2.5 --scenarios 20 --top 10
```

It writes `data/demo/diffusion.json` and `data/demo/diffusion.md`. The method
is:

1. Build the trailing 126-day lead-lag graph.
2. Select the 20 largest cross-sectional return shock days (by L2 norm) in
   that window.
3. Propagate each shock vector across the reverse lead-lag graph (`leader →
   follower`) for `max_lag` hops with geometric decay (`decay=0.5`), blending
   the direct shock and the multi-hop network cascade (`alpha=0.65`).
4. Summarize each stock's 20-scenario return distribution into a `[0, 1]`
   diffusion confidence score combining signal-to-noise and positive-scenario
   hit rate.

Current snapshot on the 100-name demo, `2026-10-23`: 196 directed edges, 20
shock scenarios, and a direct/diffused SNR correlation of `+0.66`. Highest
confidence names are MPC, VLO, TMO, and AMGN; lowest are SNPS, META, COP, and
APH.

## Joint head ablation

```bash
cd ..
make heads-eval

# Expanded cohort, all single/pair/triple combinations, and blend-weight grid
make heads-eval-expanded
```

It writes `data/demo/head_ablation.json`, `data/demo/head_ablation.md`, and the
chart `.local/heads_ablation.png` (plus `.local/heads_ablation.csv`). The test
builds point-in-time monthly graph snapshots and scores each head using only
trailing data:

- **Resilience:** beta-weighted market-shock exposure on the reverse graph.
- **Future link:** walk-forward retention/formation models → predicted graph →
  Δ PageRank.
- **Diffusion:** 20 shock scenarios → directed cascade → confidence score.

Each score is converted to a cross-sectional percentile. The evaluation target
is the next 21 trading days of simple returns. Models are each head alone,
leave-one-head-out ensembles, the method-map weighted ensemble
(`0.5/0.3/0.2`), an equal-weight ensemble, and a random baseline. Metrics are
mean Spearman IC, IC t-stat, top-minus-bottom spread, long-short Sharpe,
volatility IC, drawdown IC, and downside spread.

Current result on the 100-name demo, `2026-10-23`, 41 monthly folds
(`2023-04-20 → 2026-08-26`):

| Model | IC | IC t | LS spread | LS Sharpe | Vol IC | Drawdown IC |
|---|---:|---:|---:|---:|---:|---:|
| Resilience | +0.002 | +0.07 | -0.04% | -0.03 | -0.137 | -0.095 |
| Future link | +0.014 | +0.93 | +0.64% | +0.71 | +0.024 | +0.005 |
| Diffusion | +0.013 | +0.54 | +0.41% | +0.29 | -0.069 | -0.041 |
| Drop resilience (F+D) | +0.018 | +1.10 | +0.79% | +0.94 | -0.016 | -0.018 |
| Drop future link (R+D) | +0.008 | +0.33 | -0.16% | -0.14 | -0.148 | -0.103 |
| Drop diffusion (R+F) | +0.009 | +0.41 | +0.72% | +0.61 | -0.099 | -0.076 |
| All three (0.5/0.3/0.2) | +0.012 | +0.57 | +0.20% | +0.18 | -0.115 | -0.083 |
| All three (equal) | +0.017 | +0.93 | +0.10% | +0.09 | -0.097 | -0.072 |
| Random | -0.016 | -0.99 | -0.39% | -0.42 | +0.008 | +0.014 |

Read: **future link is the best single return head**, but its IC t-stat is
only `+0.93` on 41 folds. **Resilience is a risk head**, not a return head:
its volatility IC is `-0.137` (`t = -7.38`) and drawdown IC is `-0.095`
(`t = -4.94`), meaning higher resilience is associated with lower forward
volatility and smaller forward drawdowns. **Diffusion is a downside head**
(downside spread `+5.12%`; volatility IC `t = -2.04`). The method-map
`0.5 × resilience` weight is not supported for return prediction: dropping
resilience raises the ensemble long-short Sharpe from `0.18` to `0.94`. The
three head scores are nearly uncorrelated (max pairwise rank correlation
`0.03`), so there is ensemble diversity to exploit.

This is an initial result, not a validated strategy. The universe is a current
liquidity snapshot, the sample is 3.5 years of monthly folds, and there is no
multiple-testing correction or transaction-cost model on the spread.

### Expanded test

`make heads-eval-expanded` runs `head_ablation_expanded.py` on the 150 most
liquid current S&P 500 names with at least 2,200 daily prices (defaults can be
changed with `--universe-size` and `--min-history`). It uses the available
longer common history, applies cached point-in-time membership when forming
each evaluation cross-section, and compares all three single heads, all three
pairwise combinations, the method-map and equal-weight blends, and a 66-point
10%-step simplex of resilience/future-link/diffusion weights.

It writes `data/demo/head_ablation_expanded.json` and `.md`, plus
`.local/heads_ablation_expanded.png`, `.local/heads_ablation_weights.png`, and
`.local/heads_ablation_expanded.csv`. The weight chart is a sensitivity scan,
not an out-of-sample weight-selection test. Although evaluation applies
point-in-time membership, the fixed universe is selected by current liquidity;
delisting losses and trading costs are not included. The output therefore
remains exploratory, not a validated recommendation.

## Delisting bias adjustment

The report below is a cached pre-v2 snapshot. After rebuilding the canonical
panel, rerun `make delisting` and any strategy reports; v2 uses the full member
mask, resolves reviewed ticker aliases, and flags partial price history.

```bash
cd ..
make delisting
```

The price panel has **592 priceable names**. It excludes **235 unpriceable
index members** (191 delisted companies plus 44 rejected/recycled identities).
Simply dropping them biases the equal-weight index and every long-only
strategy upward.

`delisting.py` applies a **total-loss-on-death overlay**:

- unpriceable names are held from their first index snapshot to their last;
- while unpriceable they earn 0% (cash-like, not observed);
- on the first trading day after their last snapshot, names that have left the
  index lose **100%**;
- names still in the index at the panel end are held at 0% with no death event.

Current panel: **223 exits** are charged as total losses and **12 still-current
unpriceable names** are held at 0%. The total-loss drag is **-34.8% cumulative**
on the equal-weight index, or **-2.52% annualized**. The benchmark includes the
missing names in both numerator and denominator. Strategies are adjusted by the
same daily drag as the benchmark, which is a transparent upper bound: they still
cannot select unpriceable names.

The pre-drag top-20 long-only book was `12.07%` annual / `0.42` Sharpe. After the
benchmark-equivalent delisting drag it is `10.36%` / `0.39`; the adjusted
equal-weight index is `10.66%` / `0.71`. The buy-list gate still fails, and the
strategy's excess remains an upper bound.

It writes `data/demo/delisting.json` and `data/demo/delisting.md`. `recommend.py`
and `build_demo.py` apply the adjustment automatically.

## Files

| File | Purpose |
|---|---|
| `app.py` | FastAPI app and endpoints |
| `dashboard.html` | Single-file dashboard (no CDN, no build step) |
| `build_demo.py` | Precomputes `data/demo/backtest.json` |
| `build_demo_universe.py` | Selects the 100-name demo set and writes `data/demo/closes100.csv` |
| `build_demo_assets.py` | Precomputes leaderboard snapshots + monthly rank history for the UI |
| `recommend.py` | Long-only top-N backtest + candidate report |
| `ablation.py` | Graph-feature ablation: baseline vs classic+graph vs graph-only |
| `resilience.py` | Causal-resilience beta: market-shock exposure on the lead-lag graph |
| `future_link.py` | Future-link beta: retention + formation link models and Δ PageRank |
| `diffusion.py` | Diffusion beta: 20 shock scenarios, directed cascade, confidence score |
| `delisting.py` | Total-loss-on-death adjustment for unpriceable index members |
| `head_ablation.py` | Joint 3-head return/risk ablation + `.local/heads_ablation.png` chart |
| `head_ablation_expanded.py` | Broader head combinations + exploratory weight sensitivity |
| `pagerank.py` | Directed lead-lag graph + PageRank score (vectorized lag correlations) |
| `formulas.py` | Indicators + PageRank power iteration |
| `universe.py` | Point-in-time S&P 500 membership |
| `prices.py` | Price cache with symbol-identity checks |
| `panel.py` | Closes panel + membership mask + delistings |
| `features.py` | Leak-free features + forward-return labels |
| `backtest.py` | Walk-forward portfolio simulation + metrics |
| `ranker.py` | LambdaRank baseline |

## Caveats

- `data/raw` and `data/panel` are gitignored (bulk data). The 10 fallback
  tickers in `config.py` are committed.
- The 100-name leaderboard is a **current liquidity snapshot**, not a
  point-in-time membership screen: the 100 most liquid current S&P 500 members
  by 126-day average dollar volume. The backtest remains point-in-time on the
  592-name priceable panel, with a total-loss-on-death overlay for 223
  unpriceable index exits and 12 still-current unpriceable names. The strategy
  cannot hold unpriceable names, so its excess return is still an upper bound.
- The network graph shows only the top 30 names by PageRank; the leaderboard
  table has all 100. `build_graph` now computes the lag correlations with one
  matrix product per lag, which is ~0.3s for 100 names; default
  leaderboard/history requests still use precomputed assets.
- Sector colors and filters use current GICS labels from
  `data/demo/sectors100.json`, not point-in-time sector membership.
- `app.py` allows all CORS origins for local use; tighten before deploying.
- The leaderboard is cached per parameter set. Restart the server after
  refreshing prices, and rebuild `make demo-assets` so the default 1.5/2.5
  views do not serve a stale snapshot.
- The long-only report is a research gate, not a recommendation feed. It uses
  the 592-name point-in-time panel and a 21-day rebalance; it does not yet
  include graph features or a live paper-trading record.
- The graph-feature ablation is a first screen on the current 100-name
  liquidity snapshot. It is not a point-in-time universe and the sample starts
  in 2021, so do not treat its ranking as a buy list.
- Causal resilience is a beta graph proxy, not an identified causal effect.
  The lead-lag graph is correlational, the market-shock seed is a beta
  approximation, and the exposure ranking has not been validated on a
  point-in-time panel or against a real shock event.
- Future link is a beta topology forecast. The retention model does not beat
  persistence, the formation model has modest ranking power (AUC 0.59), and
  the 105-day overlap between training and target windows makes validation
  optimistic. It has not been tested on a point-in-time panel or paper-traded.
- Diffusion is a beta scenario-cascade proxy, not a calibrated return
  distribution. The 20 shock scenarios come from the same trailing window as
  the graph, and the confidence score has not been validated out of sample on
  the point-in-time panel.
- The joint head ablation is an initial 100-name, 41-month screen. It has no
  multiple-testing correction and no transaction costs on the long-short
  spread; the return t-stats are all below 2.
