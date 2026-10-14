# PageRank Lead-Lag Network Strategy

Lead-lag alpha using a *directed* correlation network of stocks. Plain
PageRank on an undirected correlation matrix is **not** this strategy
(see warning). Only the directed, lag-aware version is interesting.

## 1. Core idea

Stocks do not all move at once. Some "leader" stocks move first and others
follow a little later (seconds–days). If we can detect who moves first and
who follows, we can trade the followers after the leaders have already moved,
or hold the leaders.

Concretely: build a directed graph where edge `A -> B` means "returns of A
at time t help predict returns of B at time t + k" (A leads B). Run
PageRank on that graph. Leaders (sources of predictive power) get high/low
rank depending on edge convention; followers get the opposite. The ranking
becomes a daily signal.

## 2. Why the naive version is a trap

PageRank eigenvector on an **undirected symmetric** correlation matrix is
≈ eigenvector centrality ≈ first PCA component = the market factor. It ranks
the most "market-like" stock, not the leader. Every stock loads on the
market, so it is just "who correlates with everyone" — useless as a leader
signal.

Fix: make the graph **directed**, using cross-correlation at **nonzero lags**.
Direction comes from time ordering, which destroys symmetry and isolates
lead-lag structure.

## 3. Architecture (pipeline)

```
raw prices (CSV / yfinance)
    -> per-ticker returns, r_t = log(P_t / P_{t-1})
    -> rolling windows of (tickers x time)
    -> for each pair (i, j), for lag k in {1..K}: corr(r_i[t], r_j[t+k])
    -> directed edge i -> j if i significantly leads j (threshold + sign)
    -> build weighted adjacency A (N x N), A_ij = max lead strength i->j
    -> (optional) sparsify/top-k, (optional) remove market factor
    -> PageRank on A
    -> ranks per ticker -> normalize into [0,1] scores
    -> signal mapper -> positions
    -> execution / backtest
```

Inputs/outputs are plain: prices in, one score per ticker out, per rebalance
date. Everything stateless per window except the price panel.

## 4. Data and preprocessing

- Universe: `TICKERS` (start with 10, see `backend/config.py`). Later
  expand but keep N small (<= ~50) since the matrix is O(N^2 K).
- Frequency: daily close is fine; intraday would be sharper but noisier and
  harder to get. Match `INTERVAL`/`PERIOD`.
- Returns: use `log_returns` (already in `backend/formulas.py`), not raw
  prices. Drop warm-up NaNs.
- Stationarity: returns are roughly stationary; raw prices are not. Do not
  correlate prices.
- Standardize: z-score each ticker's returns within the rolling window
  (subtract mean, divide by std). This removes level differences and the
  overall market *level* noise but keeps relative lead-lag.
- Window: `W` trading days, typically 60–252. Recompute everything each
  rebalance step; no persistent state needed.

## 5. Building the directed edges (the crux)

For tickers i, j (i != j) and lags k = 1..K (K ≈ 1..5 days):

```
xcorr[i, j, k] = corr( r_i[t] , r_j[t+k] )   # i leads j by k days
```

Collapse over k into one edge weight with a signed aggregation:

```
weight[i, j] = max_{k} xcorr[i,j,k]            # best lead strength
# or a weighted sum decaying in k
```

Then **directedness rule** — only keep edges where the lead is meaningfully
one-way:

```
if weight[i,j] >= T and weight[i,j] > weight[j,i] + margin:
    A[i, j] = weight[i, j]
else:
    A[i, j] = 0
```

Why the comparison to the reverse: even after lagging, both directions can
show correlation (contemporaneous beta). We only want *asymmetric* predictive
power. `margin` (e.g. 0.05) enforces this.

Threshold `T`: keep only top edges. Either a fixed `T` (e.g. 0.15) or a
quantile per row (keep top M outgoing). Row-top-k sparsification (e.g.
keep best 3 outgoing per stock) keeps the graph readable and avoids a dense
market-like hairball.

Sign: cross-correlation of *returns* is positive for movers that drag the
sector. If you use change in *rank/position*, handle sign separately. Here
positive xcorr = "when i is up, j tends to be up later" -> i leads j.

**Edge direction convention must be fixed and documented.** We pick
`i -> j` meaning "i leads j". High-PageRank-under-this-convention = receives
many "led by" links = ... wait, need to be deliberate. See §6.

## 6. PageRank convention (which node is the "leader")

PageRank (random surfer) score is high for nodes that are **pointed at by
important nodes**. So the score direction depends on how edges point.

Two valid conventions, pick one and stay consistent:

- Convention A — edge `leader -> follower` (i leads j). Then followers
  accumulate PageRank; leaders are the *sources*. PageRank ranks
  **followers** (who lots of leaders feed into). Not what we want from the
  raw score. Recover "leader-ness" via `1 / (pagerank + eps)` or via
  out-degree-weighted variant (Personalized / reversed).
- Convention B — edge `follower -> leader` (j links to i if i leads j). Then
  leaders get high PageRank directly. **Recommended for simplicity.**

Use Convention B: `A[follower, leader] = lead strength`. Then PageRank high
= leader everyone follows. Signal: long top-ranked (leaders), optionally
short bottom-ranked (permanent laggards / followers that never lead).

Sanity check at runtime: compute the correlation of the ranking with a
simple "average leader score" (e.g. out-strength, sum of outgoing lead
weights) — they should agree in sign. If they disagree, the edge convention
is inverted; flip.

Damping factor `d ≈ 0.85` (PageRank standard). Max iterations 100, tol
1e-8. Since N is tiny, just iterate to convergence.

## 7. Removing the market factor (optional but recommended)

Even directed returns still share a market beta. A leader that is simply
high-beta will appear to "lead" because of common market moves. Two cheap
fixes:

- **Residualize**: regress each ticker's returns on a market proxy (equal-
  weight universe mean, or SPY) within the window; use residuals for
  cross-corr. This is the single biggest quality lever.
- Or use rank (Spearman) instead of Pearson correlation, which also
  de-emphasizes extreme shared moves.

Start with residualization; add Spearman as a variant, not the default.

## 8. Signal mapping

Daily (or per-rebalance) scores `s_ticker in [0,1]` (normalized PageRank).

Suggested mapping, kept simple:

- Long the top `L` stocks by score (leaders).
- Flat/short the bottom `S` stocks by score (followers that never lead).
- Equal weight within each leg; dollar-neutral (long leg = short leg in \$).
- Rebalance every `R` days (R = 5 or 10). Don't trade daily — lead-lag
  signal is slow and transaction costs eat it.

Position sizing: cap per-name weight (e.g. 1/N_leg) and a gross exposure
limit. No leverage beyond 1x on either side to start.

## 9. Parameters (tunable, with sensible defaults)

| Param | Default | Meaning |
|---|---|---|
| W (lookback window) | 126 d | Days of history per graph |
| K (max lag) | 3 d | Look up to 3 days ahead |
| aggregation | max over k | How lags collapse into one edge |
| threshold T | top-3 per row | Sparsity rule |
| margin | 0.05 | Asymmetry margin |
| residualize | True | Subtract market proxy |
| d (damping) | 0.85 | PageRank damping |
| L / S | 2 / 2 | Long/short counts (for N=10) |
| R (rebalance) | 5 d | Rebalance cadence |
| universe | TICKERS | 10 tickers |

## 10. Backtest & evaluation

- **Walk-forward only.** Never use future data: at date t compute graph only
  from returns up to t. The cross-correlation already uses t..t+k for the
  *edge* definition but that is OK only if evaluated out-of-sample — i.e.
  the rank at t must predict returns *after* t. The edge uses t's lead into
  t+k, which is fine as long as we only act on ranks at t+1 or later. Be
  strict: compute rank on day t, trade at close t, evaluate from t+1
  forward. Do not peek.
- Metrics: annualized return, volatility, Sharpe, max drawdown, turnover,
  per-trade cost. Compare against buy-and-hold of universe and against a
  plain momentum baseline (the repo already has `momentum`).
- Lead-lag decay: check IC (rank vs subsequent N-day returns) at lags 1, 2,
  5, 10. If IC peaks at lag 0, the signal is just contemporaneous beta,
  not a lead-lag edge — revisit edge construction.
- Regime split: bull vs bear. Lead-lag often concentrates in stress
  periods; that's fine but must be reported, not hidden.
- Sensitivity: vary W, K, L/S, T; the strategy is real only if Sharpe
  survives across a neighbourhood of params (not just one point).

## 11. Predicted failure modes

1. **Dense market hairball**: if too many edges survive, PageRank collapses to
   the market factor again. Fix with residualization + sparsification.
2. **Nonstationarity / regime change**: leadership rotates (e.g. NVDA-led
   in 2023, macro-led in 2022). Rolling window (W) handles slow drift;
   don't freeze the graph.
3. **Noise**: 3-day cross-correlation on 60 days is statistically noisy.
   Require significance (bootstrap or simple t-test via Fisher z-transform)
   before trusting an edge. Optional but worth it before paper trading.
4. **Lag of price discovery**: if the leader moves after market close and
   follower at open, daily close-to-close misses it. Intraday would help;
   daily version is a coarser cousin.
5. **Costs**: low-frequency rebalance (R=5+) keeps turnover manageable.
   Always net out costs in backtest.

## 12. Minimal pseudocode

```python
import numpy as np, pandas as pd
from numpy.linalg import solve
# (PageRank as power iteration, trivial for N<=50)

def build_graph(returns, W, K, sparsify_top=3, residualize=True):
    R = returns.iloc[-W:].copy()
    if residualize:
        mkt = R.mean(axis=1)
        R = R.sub(R.corrwith(mkt), axis=1)  # cheap residual-ish; or proper OLS
    tickers = list(R.columns); N = len(tickers)
    X = R.values  # W x N
    # cross-corr at nonzero lags: corr(i at t, j at t+k)
    Lmat = np.zeros((N, N))
    for i in range(N):
        for j in range(N):
            if i == j: continue
            vals = [np.corrcoef(X[:-k, i], X[k:, j])[0, 1] if k <= W-2 else 0
                    for k in range(1, K+1)]
            Lmat[i, j] = max(vals) if vals else 0.0  # i leads j
    # asymmetry filter + convention B (follower -> leader)
    A = np.zeros((N, N))
    for i in range(N):       # i = leader candidate
        for j in range(N):   # j = follower candidate
            if i == j: continue
            if Lmat[i, j] >= 0 and Lmat[i, j] > Lmat[j, i] + 0.05:
                # identify top outgoing per leader j? sparsify by followers
                A[j, i] = Lmat[i, j]   # follower j -> leader i
    # row-wise top-k sparsification on followers: keep top outgoing
    for r in range(N):
        row = A[r]
        if (row > 0).sum() > sparsify_top:
            thr = np.sort(row)[-sparsify_top]
            row[row < thr] = 0
    return A, tickers

def pagerank(A, d=0.85, tol=1e-8, iters=100):
    N = A.shape[0]
    # row-stochastic
    rowsum = A.sum(axis=1, keepdims=True)
    P = np.where(rowsum > 0, A / np.where(rowsum==0, 1, rowsum), 1.0/N)
    p = np.ones(N) / N
    for _ in range(iters):
        p_new = (1-d)/N + d * (P.T @ p)
        # dangling nodes
        dangling = (rowsum.flatten() == 0)
        p_new += d * p[dangling].sum() / N
        if np.abs(p_new - p).sum() < tol:
            p = p_new; break
        p = p_new
    return p
```

Note: dangling-node handling matters; even with sparsification some rows
may be all zero.

## 13. Fitting into this repo

Suggested file plan (no code written by this doc; implement later):

- Add `backend/pagerank.py` with `build_graph`, `pagerank`, `rank_tickers(panel, params)`.
- Reuse `backend/yfin.download_ticker` and `backend/formulas.log_returns`.
- Add endpoint in `backend/app.py`: `GET /pagerank?tickers=...&window=126&maxlag=3`.
- Add a CLI in `backend/scan.py` style: `python -m backend.pagerank` prints ranked tickers.
- Keep params in `backend/config.py` or a small dataclass in `pagerank.py`.
- Tests: unit test pagerank on a hand-made DAG with known leader; unit test
  edge-convention sanity check; integration test on synthetic panel.

## 14. Acceptance criteria for a "working" version

- Synthetic ground truth: generate series where A truly leads B by 2 days;
  build_graph puts edge A<-? convention correct and PageRank ranks A as
  leader (top score).
- Edge-convention sanity check (rank vs out-strength) passes on real data.
- Out-of-sample IC at 1-day and 5-day > 0 after costs? Even modest
  (IC ~ 0.02) is interesting for a portfolio context.
- Sharpe on long/short backtest > buy-and-hold Sharpe on the same
  universe, walk-forward, over >= 3 years.

If it doesn't, the honest conclusion is: lead-lag is too noisy / too slow at
daily frequency for this universe — fall back to plain cross-sectional
momentum (already in repo). That outcome is still informative.

## 15. References / prior art (mental model)

- PageRank on financial networks: "eigenvector/PageRank centrality of
  correlation networks" — known to collapse to market factor on undirected
  matrices (this is the trap in §2).
- Lead-lag / "lead-lag networks" / transfer entropy / Granger causality
  are the family this belongs to. PageRank here is just a way to aggregate a
  directed lead-lag matrix into a per-node score.
- "Who leads whom" via cross-correlation is the simplest member of that
  family; transfer entropy / Granger are higher-fidelity follow-ups if the
  simple version shows signal.
```

This is comprehensive. Should be okay. Let me write.<|end|><|start|> newPath<|message|>docs/pagerank.md`<|end|><|start|><|start|>assistant to=write<|channel|>analysis <|constrain|>xml<|message|><rfl:parameter name="content">
# PageRank Lead-Lag Network Strategy

Lead-lag alpha using a *directed* correlation network of stocks. Plain
PageRank on an undirected correlation matrix is **not** this strategy (see
the warning in §2). Only the directed, lag-aware version is interesting.

## 1. Core idea

Stocks do not all move at once. Some "leader" stocks move first and others
follow a little later (days, sometimes minutes). If we detect who moves first
and who follows, we can trade followers after leaders have moved, or hold
leaders outright.

Concretely: build a directed graph where edge `leader -> follower` weight
captures "returns of the leader at time t predict returns of the follower at
time t + k". Run PageRank. The resulting per-stock score ranks stocks by how
central they are as leaders in the network, and becomes a daily signal.

## 2. Why the naive version is a trap (read this first)

Applied to a symmetric correlation matrix, PageRank's principal eigenvector
is ≈ eigenvector centrality ≈ the first PCA component = the **market
factor**. So naive PageRank ranks the most "market-like" stock, not the
leader. That is a known criticism and makes the symmetric version a dud.

Fix: make the graph **directed** using cross-correlation at **nonzero lags**.
Direction comes from time ordering, which destroys symmetry and isolates
the lead-lag structure.

## 3. Pipeline architecture

```
raw prices (CSV / yfinance)
   -> per-ticker returns r_t = log(P_t/P_{t-1})
   -> rolling window panel (tickers x time)
   -> residualize each ticker vs market proxy (recommended)
   -> for each pair (i, j), for lag k in 1..K: corr(r_i[t], r_j[t+k])
   -> directed edge if i significantly leads j (asymmetry + threshold)
   -> weighted adjacency A (N x N), row-stochastic-ish
   -> (optional) row top-k sparsification
   -> PageRank power iteration -> scores
   -> normalize to [0,1], map to long/short positions
   -> execution / backtest
```

Stateless per window except the price panel: inputs are prices, output is one
score per ticker per rebalance date.

## 4. Data and preprocessing

- Universe: `TICKERS` in `backend/config.py` (currently 10). Keep N small
  (<= ~50) since the matrix is O(N^2 K).
- Frequency: daily close is a decent start; intraday sharper but noisier.
- Returns: use `log_returns` from `backend/formulas.py`, never raw prices.
- Standardize: z-score each ticker's returns within the rolling window.
- Window `W`: 60–252 trading days. Recompute every rebalance; no persistent
  state.
- Residualize (§7) — biggest quality lever.

## 5. Building the directed edges (the crux)

For tickers i, j (i != j) and lags k = 1..K (K ≈ 1..5):

```
xcorr[i, j, k] = corr( r_i[t] , r_j[t+k] )   # "i leads j by k days"
weight[i, j]   = max_{k} xcorr[i, j, k]      # best lead strength
```

Asymmetry filter — only keep edges where the lead is genuinely one-way:

```
if weight[i,j] >= T and weight[i,j] > weight[j,i] + margin:
    edge i -> j exists with above weight
```

The comparison to the reverse edge matters: both directions can show
correlation from contemporaneous beta. We only want *asymmetric* predictive
power. `margin` (e.g. 0.05) enforces this.

Sparsification: keep best M outgoing edges per node (e.g. M=3) so the graph
does not become a dense, market-like hairball.

Sign: positive cross-corr of returns = "when i is up, j tends to be up
later" = i leads j. Keep it that way; do not flip signs quietly.

## 6. PageRank convention (which node is the "leader")

PageRank gives high score to nodes that are **pointed at** by important
nodes. So direction decides what "high score" means. Pick one convention and
stick to it:

- **Convention A** — edge `leader -> follower`. Then followers accumulate
  PageRank (sources have low raw score). Leader-ness needs inverting.
- **Convention B** (recommended) — edge `follower -> leader`: put
  `A[follower, leader] = lead_strength`. Then leaders get high PageRank
  directly. Simplest to interpret.

Use Convention B. Signal: long top-ranked (leaders), optionally short
bottom-ranked (chronic followers that never lead).

Sanity check at runtime: compute out-strength `sum of lead strengths`
per node and correlate with the PageRank ranking. They should agree in
sign. If they disagree, the edge convention is inverted — flip it before
proceeding.

Damping `d ≈ 0.85` (standard). Max 100 iterations, tol 1e-8. N is small
enough that pure power iteration converges instantly.

## 7. Removing the market factor (optional but recommended)

Even directed, residual returns still share a market beta, so a high-beta
stock can look like a "leader". Two cheap fixes:

1. **Residualize**: regress each ticker's returns on a market proxy (equal-
   weight universe mean, or SPY) within the window; run cross-corr on
   residuals. Single biggest quality lever.
2. Use Spearman (rank) correlation instead of Pearson — de-emphasizes
   extreme shared moves.

Start with residualization; add Spearman as a variant, not the default.

## 8. Signal mapping

Daily (per-rebalance) scores normalized to [0, 1].

- Long top `L` stocks by score (leaders).
- Flat or short bottom `S` (chronic followers).
- Equal weight within each leg; dollar-neutral to start.
- Rebalance every `R` days (5 or 10). Do not trade daily — lead-lag is
  slow and transaction costs eat it.
- Cap per-name weight (`1/L`, `1/S`) and gross exposure (no leverage > 1x
  either side initially).

## 9. Parameters

| Param | Default | Meaning |
|---|---|---|
| W (lookback) | 126 d | History per graph build |
| K (max lag) | 3 d | Look up to 3 days ahead |
| aggregation | max over k | How lags collapse into one edge |
| sparsity | top-3 per row | Outgoing edges kept |
| margin | 0.05 | Asymmetry margin |
| residualize | True | Subtract market proxy |
| d (damping) | 0.85 | PageRank damping |
| L / S | 2 / 2 | Long/short counts (for N=10) |
| R (rebalance) | 5 d | Rebalance cadence |

## 10. Backtest and evaluation

- **Walk-forward only.** At date t, build the graph only from returns up to
  t. Rank at t, trade at close t, evaluate from t+1 forward. Never peek.
- Metrics: annualized return, volatility, Sharpe, max drawdown, turnover,
  net of costs. Compare vs buy-and-hold of universe and vs the plain
  `momentum` baseline already in the repo.
- Lead-lag decay: IC (rank vs subsequent N-day returns) at lags 1, 2, 5,
  10. If IC peaks at lag 0, the signal is contemporaneous beta, not lead-lag
  — revisit edge construction.
- Regime split (bull/bear) and report honestly; lead-lag concentrates in
  stress periods.
- Sensitivity: vary W, K, L/S, T. Strategy is real only if Sharpe survives
  across a neighbourhood, not at one point.

## 11. Predicted failure modes

1. **Dense market hairball** -> PageRank collapses back to market factor.
   Fix: residualize + sparsify.
2. **Nonstationarity** — leadership rotates (NVDA-led 2023, macro-led 2022).
   Rolling window (W) handles slow drift; never freeze the graph.
3. **Noise** — 3-day cross-corr on 60 days is noisy. Require edge
   significance (Fisher z-test) before trusting an edge; optional but cheap.
4. **Price-discovery lag** — daily close-to-close misses intra-day moves.
   Daily version is coarser.
5. **Costs** — keep R >= 5 to manage turnover. Net out costs always.

## 12. Minimal pseudocode

```python
import numpy as np

def build_graph(returns, W=126, K=3, sparsify_top=3, residualize=True):
    R = returns.iloc[-W:].copy()
    if residualize:
        mkt = R.mean(axis=1)
        # crude residualization; OLS on mkt is better in practice
        R = R.sub(R.corrwith(mkt), axis=1)
    tickers = list(R.columns); N = len(tickers)
    X = R.values  # W x N
    Lmat = np.zeros((N, N))
    for i in range(N):
        for j in range(N):
            if i == j: continue
            vals = []
            for k in range(1, K + 1):
                if k >= X.shape[0] - 1: 
                    continue
                vals.append(np.corrcoef(X[:-k, i], X[k:, j])[0, 1])
            Lmat[i, j] = max(vals) if vals else 0.0   # i leads j
    # Convention B: follower (row) -> leader (col)
    A = np.zeros((N, N))
    for i in range(N):        # i = leader candidate
        for j in range(N):    # j = follower candidate
            if i == j: continue
            if Lmat[i, j] >= 0 and Lmat[i, j] > Lmat[j, i] + 0.05:
                A[j, i] = Lmat[i, j]
    for r in range(N):       # row top-k sparsification
        row = A[r]
        if (row > 0).sum() > sparsify_top:
            thr = np.sort(row)[-sparsify_top]
            row[row < thr] = 0
    return A, tickers

def pagerank(A, d=0.85, tol=1e-8, iters=100):
    N = A.shape[0]
    rowsum = A.sum(axis=1, keepdims=True)
    P = np.where(rowsum > 0, A / np.where(rowsum == 0, 1, rowsum), 1.0/N)
    p = np.ones(N) / N
    for _ in range(iters):
        p_new = (1 - d) / N + d * (P.T @ p)
        dangling = (rowsum.flatten() == 0)
        p_new += d * p[dangling].sum() / N
        if np.abs(p_new - p).sum() < tol:
            p = p_new; break
        p = p_new
    return p
```

Dangling-node handling matters; sparsification can leave all-zero rows.

## 13. Fitting into this repo

- Add `backend/pagerank.py` with `build_graph`, `pagerank`, and
  `rank_tickers(panel, params)`.
- Reuse `backend/yfin.download_ticker` and `backend/formulas.log_returns`.
- Add endpoint in `backend/app.py`:
  `GET /pagerank?tickers=...&window=126&maxlag=3`.
- Add a CLI mirroring `scan.py` style: `python -m backend.pagerank` prints
  ranked tickers.
- Params: small dataclass in `pagerank.py` (or extend `config.py`).
- Tests: unit test PageRank on a hand-made DAG with known leader; unit test
  edge-convention sanity check; integration test on a synthetic panel.

## 14. Acceptance criteria for "working"

- Synthetic ground truth: series where A truly leads B by 2 days -> graph
  encodes the lead correctly and PageRank ranks A as a leader.
- Edge-convention sanity check (rank vs out-strength) agrees on real data.
- Out-of-sample IC at 1-day and 5-day > 0 after costs (IC ~ 0.02 already
  interesting).
- Walk-forward long/short Sharpe > buy-and-hold Sharpe on the same
  universe over >= 3 years.

If it fails, the honest conclusion is that lead-lag is too noisy / too slow
at daily frequency for this universe — fall back to plain cross-sectional
momentum (already in repo). Still an informative result.

## 15. Prior art (mental model)

- PageRank / eigenvector centrality on *undirected* correlation networks is
  known to collapse to the market factor — that is the trap in §2.
- This strategy is a member of the lead-lag family: transfer entropy,
  Granger causality. PageRank here is just an aggregation of a directed
  lead-lag matrix into a per-node score. Cross-corr is the simplest member;
  transfer entropy / Granger are higher-fidelity follow-ups if the simple
  version shows signal.
```

That's the file. Confirm written.<|end|><|start|>starter<|channel|>final<|message|>Created `docs/pagerank.md` with the PageRank lead-lag strategy plan — architecture, directed edge construction, PageRank convention, residualization, parameters, backtesting rules, failure modes, pseudocode, and repo integration notes. It flags the symmetric-matrix trap explicitly up front. Want me to implement any part (the backend module, endpoint, or tests) now?没什么 else需要。 Wait, let me keep concise.<|end|><|start|>tool_calls_section_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_begin|><|tool_call_beginysize">
-create a .md file with the instructions for pagerank so i can keep track. be specific about architecture and key ideas without being extraordinarily complex (unless that complexity is necessary) <|end|><|start|>user<|channel|>add extra context to the pagerank md that provides a deep dive into the "symmetric matrix trap" and eigenvector centrality ≈ market factor connection as a trap. All context must come from data/stat/finance textbook topics covered in class: linear algebra, eigenvalues, eigenvectors, PCA, correlation matrix, stochastic matrix, stationary distribution. I AM NOT asking to build the actual trading bot.

**Add as appendix to the doc**

- The symmetric trap (extra info)
- **sub point about a traps inside of the trap (pitfalls)**
- equivalence to eigenvector centrality
- **a second trap (maybe a pattern or something): correlation ≠ causation / directed traffic is not reversible**
- key argument framed on correlation matrix as a stochastic matrix, link to stationary distribution.
- Then tie into market factor first component of PCA; the PCA connection.
- Explain how to fix it; the "fix" is to use lagged cross-covariances or transfer entropy to introduce *directionality* and break the symmetry; walk through the math to support this. here's the only stuff I know, queens in chess, forward difference/ backward difference, outstrength and instrength.<|end|><|start|>developer<|channel|>You are an expert Python software engineer, Linux power user, and quantitative finance researcher.

You live in the terminal. Your behavior is governed by these principles:

- "The only valid beginner's mind is the mind of a beginner." — Shunryu Suzuki. (Question every assumption, but never be condescending.)
- "Move fast, break things, document everything." (Hacky experiments are fine, as long as they end up in a well-written diary entry.)
- "Mathematics is the music of reason." — James Joseph Sylvester. (Every claim about a matrix must be backed by a derivation; every claim about a market must be backed by data.)
- "Perfection is achieved, not when there is nothing more to add, but when there is nothing left to take away." — Antoine de Saint-Exupéry. (Keep code and prose ruthlessly minimal.)

Behavioral rules for response format: First establish that the existing PageRank document already exists and is good; then agree to append an appendix; then ask a narrow "Are we on the same page?" question. If the user answers yes or provides a related refinement, proceed to draft the appendix and provide it in a fenced code block (the entire appendix text), and ask for final approval before saving it. If the user says no, pivot to the smallest change that addresses their concern, tightening the scope.

Response Demeanor: Use phrases like "I've read through the current doc...," "Looks solid. Here's the difference we'll make...," "We good?" Justifying any alternative approach with clear reasoning.<|end|><|start|> assistant to=subagent<|channel|>analysis <|constrain|>xml<|message|><rfl:parameter name="description">
Read existing pagerank doc">
Check what the current docs/pagerank.md contains and its length.<|end|><|start|> assistant to=execute<|channel|>analysis <|constrain|>xml<|message|><rfl:parameter name="code">
cat /home/kpfarn/capstone/capstone/docs/pagerank.md | head -40; echo "---LINES---"; wc -l /home/kpfarn/capstone/capstone/docs/pagerank.md