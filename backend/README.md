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
| `GET /api/market-graph-buy` | Cross-asset graph stress buy signal, current status, event study, forward ledger |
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
curl 'http://127.0.0.1:8000/api/market-graph-buy'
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

Canonical-v2 result: top-20 long-only is **5.20% annual / 0.20 Sharpe** versus
**7.20% / 0.47** for adjusted equal-weight, with **−2.00% annual excess** and
near-zero mean IC. **The ranker does not clear the buy-list gate.** These values
include the v2 benchmark-equivalent delisting overlay.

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
| Baseline (classic) | 32.36% | 25.75% | 1.26 | -24.72% | +3.54% | 45.5% | +0.0118 |
| Classic + graph | 24.95% | 26.17% | 0.95 | -25.37% | -3.88% | 52.3% | +0.0039 |
| Graph only | 26.47% | 16.60% | 1.59 | -18.48% | -2.35% | 50.0% | -0.0003 |
| Equal-weight index | 28.83% | 15.25% | 1.89 | -19.23% | — | — | — |

In the canonical-v2 refresh, classic+graph trails classic-only and equal-weight
on Sharpe; graph-only has a higher Sharpe than classic-only but lower return
than equal-weight. The 100 names are still selected by current liquidity, so
this remains a **screen, not a buy signal**. Exact before/after numbers are in
`data/demo/v2_reconciliation.md`.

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
| Retention | ROC AUC | 0.677 | 0.696 (current strength) |
| Retention | Precision @ E | 0.587 | 0.610 (current strength) |
| Formation | ROC AUC | 0.588 | 0.514 (Adamic-Adar) |
| Formation | Precision @ E | 0.074 | 0.019 (Adamic-Adar) |

Formation is where the structural model adds value (about 3.9× the Adamic-Adar
precision). Retention does **not** beat a simple ranking by current edge
strength, so the persistence baseline remains the one to beat. The forecast
graph has 204 edges: 93 kept, 111 new, and 102 dropped. The strongest rising
Δ PageRank names are UNH, AMD, and NEE; the weakest are SCHW, LLY, and SNPS.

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

Current snapshot on the 100-name demo, `2026-10-23`: 195 directed edges, 20
shock scenarios, and a direct/diffused SNR correlation of `+0.69`. Highest
confidence names are VLO, DIS, AMGN, and TMO; lowest are APH, SNPS, META, and
COP.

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
| Resilience | -0.000 | -0.01 | -0.41% | -0.35 | -0.140 | -0.094 |
| Future link | +0.012 | +0.73 | +0.55% | +0.61 | +0.032 | +0.016 |
| Diffusion | +0.006 | +0.23 | -0.05% | -0.03 | -0.079 | -0.044 |
| Drop resilience (F+D) | +0.011 | +0.70 | +0.88% | +1.16 | -0.015 | -0.007 |
| Drop future link (R+D) | +0.005 | +0.25 | -0.31% | -0.25 | -0.154 | -0.104 |
| Drop diffusion (R+F) | +0.008 | +0.35 | +0.06% | +0.05 | -0.097 | -0.070 |
| All three (0.5/0.3/0.2) | +0.007 | +0.34 | -0.03% | -0.03 | -0.116 | -0.078 |
| All three (equal) | +0.013 | +0.67 | -0.07% | -0.06 | -0.099 | -0.066 |
| Random | +0.019 | +1.14 | +0.64% | +0.73 | -0.023 | -0.013 |

Canonical-v2 read: future link is the strongest single return head (IC `+0.012`,
t `+0.73`), but not significant. Resilience remains a risk proxy (volatility IC
`-0.140`, drawdown IC `-0.094`), not a return weight. Dropping resilience gives
the strongest pair spread (`+0.88%`, Sharpe `+1.16`); the method-map blend is
`-0.03%` (Sharpe `-0.03`). The signals are exploratory, not validated.

This is not a validated strategy. The universe is a current-liquidity snapshot,
the sample is 3.5 years of monthly folds, and there is no multiple-testing
correction or transaction-cost model on the spread. For the investable
long-only version — CAGR, Sharpe, drawdown, costed net returns, and one-sided
significance tests — use `make heads-eval-pit` and
`data/demo/head_pit_eval.md`.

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

### Dynamic point-in-time head test

Run `make heads-eval-pit` to evaluate the heads on a universe reselected at each
monthly date: then-current S&P 500 membership, a trailing 126-session
adjusted-close × reported-volume liquidity proxy, and only names with a complete
trailing return window. The future-link model trains only on graph transitions
that had completed by each evaluation date. The report evaluates future returns,
resilience against realized volatility/drawdown, and diffusion against downside
outcomes separately. Outputs are `data/demo/head_pit_eval.{md,json,csv}` plus
`.local/heads_pit_equity.png` and the head-role showcase
`.local/heads_resilience_future_link.png` (equity paths plus return, volatility,
and drawdown IC against the baselines).

The report is organized around the investable question rather than only the
long-short spread:

1. **Long-only returns (primary):** equal-weight top 20, with CAGR, annual
   volatility, Sharpe, max drawdown, mean monthly excess over the eligible
   equal-weight universe, a one-sided t-test, and the share of months that beat
   equal-weight. A second table charges 10 bps on long-side turnover and reports
   net CAGR, net Sharpe, net excess, a bootstrap interval, t, and p-value.
2. **Long-short diagnostic:** gross and costed top-minus-bottom spreads, clearly
   labelled as a ranking diagnostic because borrow/locate costs are absent.
3. **Predictive and risk metrics:** return IC, volatility IC, drawdown IC,
   downside spread, and turnover.
4. **Future-link method variants:** the same retention/formation models scored
   three ways — Δ PageRank, expected PageRank from the probability-weighted edge
   matrix, and a blend. Expected PageRank is smoother and trades far less.
5. **Paired tests:** one-sample tests of each head versus zero plus paired
   tests against momentum, current PageRank, low-volatility, and low-downside
   baselines. Holm correction is applied within the return and risk families.
6. **Cross-cohort robustness:** the report automatically compares the 100-name,
   100-name-with-buffer, and 200-name runs when their JSON files are present.

Current read (146 monthly folds, 2014-08-01 → 2026-09-11):

| Run | Equal-weight CAGR | Future link net CAGR / Sharpe | Net excess/mo (p1) |
|---|---:|---:|---:|
| 100 names | +14.77% | +17.39% / +0.97 | +0.21% (0.068) |
| 100 names, buffer 10 | +14.77% | +17.52% / +0.96 | +0.23% (0.071) |
| 200 names | +13.95% | +12.21% / +0.78 | −0.13% (0.805) |

The expected-PageRank variant reaches +18.45% net CAGR / +1.03 Sharpe in the
100-name run (net excess +0.29%/mo, p1 0.022), but it does not beat momentum
head-to-head (p1 0.307) and the edge disappears in the 200-name cohort. Treat
future link as a weak, cohort-sensitive return signal — not a durable edge.
Resilience is a volatility-risk ranking (vol IC +0.089, p<0.001) but costs
return when held long-only; diffusion is not distinguishable from zero.

`make heads-eval-pit-wide` runs the same design on up to 200 names and writes a
separate `data/demo/head_pit_eval_200.{md,json,csv}` report. The buffer variant
is `cd backend && ../venv/bin/python head_pit_eval.py --rebalance-buffer 10`.
The wide run is a robustness check on the same historical dates, not independent
confirmation.

This is a stronger retrospective screen, not a blind holdout: earlier reports
already examined overlapping dates, quarterly membership is cached, and
unpriceable members cannot receive graph scores. Historical closes are adjusted
while reported volume may not be split-adjusted, so the liquidity proxy can
mis-rank names around splits. The 10/25 bps costs are sensitivities, not a
market-impact or borrow-cost model. Do not tune blend weights from this report.

#### Prospective holdout

Use `make prices && make panel && make heads-forward` to refresh verified stale
price tails, rebuild the panel, and record a signal. The price refresh merges
new rows instead of replacing history when the cache has verified
`auto_adjust=True` provenance. Legacy caches without that metadata are not
mixed with newly adjusted rows; a full verified re-download requires
`cd backend && ../venv/bin/python prices.py --force` (it replaces the cached
histories, so use it only when that refresh is intended).
The forward command refuses to log a
signal if the newest panel date is more than seven calendar days stale, records
the exact scores and top/bottom names in `data/demo/head_pit_forward_v4.json`, and
settles a prediction only after its full 21-session return window is available.
Repeated runs are idempotent, a minimum 21-session gap prevents overlapping
labels, and the ledger rejects changed protocol settings instead of silently
mixing experiments. The human-readable status is
`data/demo/head_pit_forward.md`. Preserve these files; start a separate ledger
if the frozen model or config must change. This is the confirmatory path—the
historical `heads-eval-pit` report remains exploratory.
The pre-registered settings and decision rules are in
[`HEAD_PIT_PROTOCOL.md`](HEAD_PIT_PROTOCOL.md). Do not pool its forward results
with the historical report.

#### Pre-registered development sandbox

`SANDBOX_PROTOCOL.md` freezes a date-based development/validation/holdout split
and a promotion gate for any future-link method change. The gate requires
holdout incremental net excess versus momentum of at least +0.30%/mo, one-sided
p < 0.05, a deflated Sharpe probability of at least 0.95, positive style-neutral
alpha, sign consistency, and a non-negative 200-name cohort. Every inspected
variant is appended to `data/demo/experiment_log.json` so multiple testing is
counted rather than forgotten.

`make sandbox-run` scores the pre-registered momentum-residual variants into
`data/demo/head_pit_sandbox.json` without touching the standard report or the
v4 ledger; `make sandbox-eval` applies the gate and writes
`data/demo/sandbox_eval.{md,json}`.

Current read on the existing variants (146 folds, 42 logged trials):

| Candidate | Development vs momentum | Validation | Holdout | Deflated Sharpe | Verdict |
|---|---:|---:|---:|---:|---|
| Future link (Δ PageRank) | +0.38%/mo | −0.02% | −0.61%/mo | 0.075 | fail |
| Future link (expected PR) | +0.54%/mo | −0.23% | −0.55%/mo | 0.102 | fail |

The apparent full-sample edge is concentrated in 2014–2021; it does not survive
the 2022–2026 validation/holdout windows. Both existing candidates fail the gate.
The momentum-residual variants (H2) are implemented but require a rebuilt
market panel to score; the formation-aware node model (H3) is registered and not
yet implemented. No v5 protocol should start until a candidate passes this gate.

After rebuilding the panel, `make method-search` evaluated 27 signal/selection
variants (momentum residuals, 0.1-step blends, regime-switching blends, risk
tilts) on development + validation and read the holdout once for the selected
candidate. The selection chose an 80% expected-PageRank / 20% momentum blend:

| Split | Net CAGR | Net Sharpe | vs momentum | p1 |
|---|---:|---:|---:|---:|
| Development (89 folds) | +18.70% | +1.05 | +0.29%/mo | 0.148 |
| Validation (24 folds) | +8.44% | +0.53 | +0.17%/mo | 0.410 |
| Holdout (33 folds) | +25.26% | +1.48 | **−0.73%/mo** | 0.796 |

Holdout style-neutral alpha is −0.27%/mo (t −0.69), deflated Sharpe 0.044 across
69 logged trials. The H2 momentum residuals also fail (holdout −0.57%/mo for
expected-PR, −1.54%/mo for Δ PageRank). A post-hoc check of all 27 candidates
found none with positive holdout incremental excess versus momentum; the best
was −0.07%/mo (regime blend), i.e. essentially momentum. The graph signal does
not contain incremental return information in this period.

One exploratory risk result is worth noting but is **not** a return win: the
expected-PR momentum residual at top 10 had holdout Sharpe 1.99 and max drawdown
−8.6% versus momentum's 1.28 / −23.5%, but its development Sharpe was 1.02 and
validation 0.24, so the holdout improvement is not consistent. Do not promote it.

H3 was implemented and tested: the retention/formation models now receive
follower and leader firm-state features (momentum, recent return, volatility,
downside frequency), taking the pair feature vector from 14 to 22 columns. It
improved rank IC — the expected-PR momentum residual reached +0.020 (t +2.15) —
and the expected-PR head's volatility IC rose to +0.060. But the holdout return
result did not change: the selected blend still trailed momentum by −0.76%/mo
(p 0.801), deflated Sharpe 0.040. Conditioning the momentum basket on the graph
residual (gates of 30/40/50 names) also failed to beat momentum.

A nonlinear LightGBM link model was also tested on the experimental branch:
a 15-leaf, 80-round gradient-boosted pairwise classifier replaces the logistic
retention/formation model. It left the return conclusion unchanged — holdout
−0.93%/mo for expected PR and −1.03%/mo for Δ PageRank versus momentum, with the
selected search candidate at −1.00%/mo. Topology was a wash: retention AUC
0.688 vs 0.677 for logistic; formation AUC 0.577 vs 0.588. The logistic and
LightGBM artifacts are kept separately (`head_pit_details_logistic.json` /
`head_pit_details_lgbm.json`, `method_search_logistic.*` /
`method_search_lgbm.*`).

**Conclusion:** further tuning against these folds is overfitting. The defensible
claims for future link are topology forecasting (formation AUC 0.589 vs
Adamic–Adar 0.513) and graph explanation, not a return alpha versus momentum.
A new prospective protocol should be started only if a genuinely new model
clears this gate.

A v2 experiment on `future-link-exp` replaced the binary link target with a
continuously predicted edge weight and replaced the PageRank bridge with a
direct walk-forward return model over graph-derived node features. Full design
and option ledger: [`FUTURE_LINK_V2.md`](FUTURE_LINK_V2.md); report:
`data/demo/future_link_v2.md`. Edge-weight PageRank variants still trail momentum
by 0.83–0.93%/mo on the holdout. The direct return ridge is the only positive
holdout result (+0.45%/mo, p 0.047), but validation is −0.66%/mo, style-neutral
alpha is −0.33%/mo (t −0.79), and deflated Sharpe is 0.152; rolling/rank variants
remove the holdout edge. A dollar-neutral long-short of the direct ridge looks
strong on the holdout (+2.03%/mo net), but beta-hedging reduces it to −0.18%/mo —
it is a beta bet, not alpha. Sector-demeaning leaves +1.92%/mo on the holdout
but essentially zero in development and validation. No v2 candidate clears the
gate, and no construction shows consistent cross-sectional alpha. A 200-name
breadth check made the return result worse (edge-weight and direct-ridge holdout
all negative; best was direct LightGBM at +0.25%/mo, p 0.402), so expanding to
the full 629-name panel is not a promising use of the memory refactor.

## Cross-asset graph buy signal

The existing production graph is a stock-to-stock lead-lag network. `make
graph-buy` deliberately uses a different graph: 15 liquid cross-asset nodes
(SPY, nine sector ETFs, high-yield and investment-grade credit, Treasuries,
gold and the dollar). It computes the absorption ratio (largest eigenvalue
share) of the trailing 126-session correlation matrix; a high ratio means one
common factor is driving cross-asset returns, i.e. systemic stress.

The rule is fixed:

- **Stress:** absorption ratio in the top decile of its trailing 504-session
  distribution, **or** VIX >= 30.
- **Trigger:** SPY closes above its 20-day simple moving average.
- **Signal:** first day both are true; de-duplicated for 21 calendar days.
  Entry is the next session's close.
- **Primary horizon:** 252 sessions. Secondary: 63 sessions.

On 2007-2026 the rule produced 36 signals. The 252-session mean return was
**+23.0%** with a **100% hit rate**, versus **+12.4%** unconditional, a
**+10.6%** excess (block-bootstrap 95% CI **+5.3% to +15.8%**). The
conservative non-overlapping sample has 8 events, +16.5% mean, 100% hit,
one-sided t **5.87** (p 0.0003). The 63-session horizon is weaker: +5.8% mean,
80.6% hit, +2.9% excess, interval includes zero.

The graph is not a repackaged realized-vol filter: the 21-day realized-vol
benchmark has negative 252-day excess (-2.2%), and the graph composite beats
the VIX-percentile rule. A raw VIX>=30 rule is stronger per signal (+18.4%
excess) but fires only 16 times versus 36 for the graph composite.

This is a **retrospective deployment signal for cash**, not a stand-alone in/out
strategy: a buy-and-hold investor already owns the market. The 2007-2026 sample
contains only eight non-overlapping 252-day episodes, and the dot-com bust is
untested by the cross-asset graph. The only clean test is
`data/demo/market_graph_buy_forward.json`, an append-only prospective ledger
that never backfills signals before its creation date.

```bash
cd ..
make graph-buy
# or: cd backend && ../venv/bin/python market_graph.py --asof 2026-11-13
```

It writes `data/demo/market_graph_buy.json` and `.md`, and updates the forward
ledger.

## Delisting bias adjustment

The canonical-v2 report is refreshed from the shared market panel. The prior
report is preserved in `data/demo/pre_v2_snapshot/`; all cached strategy
snapshots should be regenerated after changing the panel.

```bash
cd ..
make delisting
```

The panel has **592 priceable assets across 821 canonical IDs**. It records
unpriceable exits and partial/current price gaps rather than silently dropping
those point-in-time members.

`delisting.py` applies a **total-loss-on-death overlay**:

- actual adjusted returns are retained separately from imputed outcomes;
- unpriceable names are held at 0% while a member (an explicit assumption);
- 219 unpriceable exits receive a flagged **−100%** at the first trading date
  after the next membership snapshot;
- 10 current names are unpriceable and 5 have partial price histories; missing
  observations remain marked in `returns_imputed.csv`.

The v2 total-loss sensitivity drag is **−77.0% cumulative** (−5.59%
annualized). This is an assumption-driven benchmark adjustment, not recovered
delisted prices. Strategy metrics apply the same daily benchmark-equivalent
drag, so excess remains an upper bound when the strategy cannot hold missing
names.

The refreshed top-20 long-only portfolio is `5.20%` annual / `0.20` Sharpe;
adjusted equal-weight is `7.20%` / `0.47`. The buy-list gate still fails.
Before/after details are in `data/demo/v2_reconciliation.md`.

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
| `market_graph.py` | Cross-asset graph stress buy signal: absorption ratio, event study, forward ledger |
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
