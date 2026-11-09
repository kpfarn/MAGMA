# Future-link v2 design and option ledger

**Branch:** `future-link-exp`  
**Module:** `backend/future_link_v2.py`  
**Report:** `data/demo/future_link_v2.{md,json}`

This document records exactly which of the proposed improvement ideas were
implemented, which were deliberately left out, and why. The goal is to make the
verdict interpretable: a failure here means these specific changes did not work,
not that every possible graph method was exhausted.

## Motivation

The v1 head predicts a **binary next-month graph**, then ranks stocks by
PageRank of that graph. Two weak links were identified:

1. The binary edge target throws away the lead-lag **weight** (correlation
   strength), which is the economically meaningful quantity.
2. PageRank centrality is a hand-specified bridge to returns. The model never
   learns which graph positions predict returns.

v2 changes both, while keeping the point-in-time universe, graph construction,
monthly cadence, horizon, and cost model fixed.

## Implemented options

### 1. Continuous edge-weight target

`head_pit_eval.make_link_examples` now stores:

- `current_weight`: current lead-lag correlation for the pair.
- `next_weight`: next-month lead-lag correlation (0 if the edge disappears).

Retention and formation are separate **regression** tasks:

- **Retention:** current edges → next weight (0 for dropped edges).
- **Formation:** currently absent pairs → next weight (0 for pairs that never form).

Training uses all positive-weight pairs and a deterministic 10:1 sample of
zero-weight pairs, capped at 40,000 rows, mirroring the v1 classifier's balance.

### 2. Two edge-weight model families

- **Ridge regression** — the primary model. Standardized features, L2 penalty
  `ridge_alpha = 10`, closed-form solution.
- **LightGBM regressor** — secondary nonlinear check. 15 leaves, 60 rounds,
  `lambda_l2 = 1`, single-threaded and deterministic.

Both are trained walk-forward on completed transitions only.

### 3. Weighted forecast graph

The predicted retention and formation weights are combined into an
`n × n` expected adjacency. Three scores are evaluated:

- **Weighted PageRank** of the full predicted weighted graph.
- **Top-3-sparsified weighted PageRank**, matching the original graph density.
- **Weighted Δ PageRank** versus the current weighted graph.

### 4. Direct return bridge (the main change)

Instead of using PageRank directly, v2 builds node-level features from the
predicted graph and trains a walk-forward cross-sectional return model.

Node features:

| Feature | Source |
|---|---|
| Current PageRank | Current weighted graph |
| Expected PageRank | Predicted weighted graph |
| Δ PageRank | Expected − current |
| Expected in/out degree | Predicted weighted graph |
| Current in/out degree | Current binary graph |
| Weight to top-10 leaders | Predicted graph × current top leaders |
| Neighbour momentum | Predicted-graph-weighted leader momentum |
| Neighbour risk | Predicted-graph-weighted leader volatility |
| Momentum | 126d skip 21d |
| Low volatility | Trailing volatility |
| Low downside frequency | Trailing negative-return frequency |
| Resilience | Causal-resilience beta head |

Two direct model families are trained walk-forward on prior folds' realized
21-day returns:

- **Ridge regression** — primary. Variants: expanding window, rolling 48-fold
  window, raw-return target, and cross-sectional rank target.
- **LightGBM regressor** — secondary. Variants: expanding and rolling 48-fold.

Features are z-scored cross-sectionally per fold before pooling. The edge-score
rows are cached in `data/demo/future_link_v2_cache.pkl`; `--reuse-cache` skips
the expensive edge-model training when only the direct variants change.

### 5. Evaluation

Unchanged from the sandbox gate:

- Point-in-time top-100 universe reselected monthly.
- 126-session graph, 21-session horizon.
- Equal-weight top-20 long-only.
- 10 bps (and 25 bps sensitivity) on long-side turnover.
- Development (2014–2021), validation (2022–2023), holdout (2024–2026).
- Promotion requires holdout incremental net excess vs momentum ≥ +0.30%/mo,
  p < 0.05, deflated Sharpe ≥ 0.95, style-neutral alpha t ≥ 1.645, and positive
  development/validation.

## Deliberately not used in this pass

These remain open, but were not mixed into v2 so the result is interpretable:

- Sector, supply-chain, news, or options-flow graphs.
- GNN / node embeddings (PyTorch is not installed in this environment).
- A different universe (full 592 names, small/mid caps).
- A different horizon (5-day or 63-day).
- Long-short, sector-neutral, or beta-neutral portfolios.
- Borrow, market-impact, or tax costs.
- A new prospective ledger.

## Leakage controls

- Graph and node features at date `t` use only the trailing window.
- Edge models train on transitions whose next graph is complete by `t`.
- Direct return models train only on prior folds whose 21-day outcomes are
  complete by `t`.
- The final-snapshot pair features are computed on the fly with the same
  trailing history.

## Running

```bash
make future-link-v2
# or
cd backend && ../venv/bin/python future_link_v2.py
```

## Results

128 evaluable folds, 2016-02-02 → 2026-09-11 (the direct model starts after its
training window). Holdout is 2024–2026.

| Candidate | Dev vs mom | Val vs mom | Holdout vs mom | p1 | Alpha t | DSR | Verdict |
|---|---:|---:|---:|---:|---:|---:|---|
| Edge weight ridge → PageRank | +0.37% | −0.08% | −0.93% | 0.814 | −0.24 | 0.008 | fail |
| Edge weight ridge → PageRank (top-3) | +0.20% | −0.28% | −0.83% | 0.823 | −0.27 | 0.016 | fail |
| Edge weight LightGBM → PageRank | +0.33% | −0.33% | −0.85% | 0.799 | −0.32 | 0.012 | fail |
| Edge weight ridge Δ PageRank | −0.23% | −0.76% | −1.66% | 0.981 | −0.01 | 0.000 | fail |
| **Direct return ridge** | +0.28% | −0.66% | **+0.45%** | **0.047** | −0.79 | 0.152 | fail |
| Direct return ridge (rolling 48) | +0.32% | −0.11% | −0.02% | 0.519 | −0.45 | 0.069 | fail |
| Direct return ridge (rank target) | +0.14% | −0.30% | −0.16% | 0.639 | −0.60 | 0.094 | fail |
| Direct return ridge (rolling, rank) | +0.09% | −0.53% | −0.28% | 0.632 | −0.04 | 0.056 | fail |
| Direct return LightGBM | +0.03% | −0.63% | +0.23% | 0.333 | −0.33 | 0.119 | fail |
| Direct return LightGBM (rolling 48) | +0.30% | −1.57% | +0.19% | 0.425 | +0.89 | 0.223 | fail |

### What this rules out

- **Binary → continuous edge target** does not rescue the return signal. The
  weighted PageRank variants still trail momentum in the holdout by 0.8–0.9%/mo.
- **Ridge vs LightGBM** for edge weights makes no material difference.
- **Full weighted graph vs top-3 sparsification** makes no material difference.
- **Expanding vs rolling direct model** and **raw vs rank target** do not produce
  a consistent edge. Rolling/rank variants remove the holdout bump and make the
  result more honest: the direct ridge advantage is regime-specific.

### Long-short and neutral diagnostics

The dollar-neutral long-short is strong on the holdout for the direct ridge
(+2.03%/mo net at 10 bps), but it is almost entirely market beta: hedging the
portfolio beta reduces it to −0.18%/mo. Sector-demeaning the score leaves
+1.92%/mo net on the holdout (gross t +1.81, p 0.040), but development and
validation are approximately zero (+0.03%/mo and +0.01%/mo net). The same
pattern holds for LightGBM: holdout dollar long-short +1.10%/mo, beta-neutral
+0.43%/mo, development/validation negative.

| Construction (direct ridge) | Development | Validation | Holdout |
|---|---:|---:|---:|
| Dollar-neutral top/bottom 20, net | +0.25%/mo | +0.09%/mo | +2.03%/mo |
| Beta-neutral, net | −0.57% | +0.12% | −0.18% |
| Sector-demeaned, net | +0.03% | +0.01% | +1.92% |

So the holdout short-horizon long-short result is either a beta bet (dollar
construction) or a holdout-only sector effect (sector construction). It is not a
consistent cross-sectional alpha. Present it as a lead for a new sample, not as
evidence of a working method.

### Breadth check: 200 names

The same v2 pipeline was rerun with a 200-name universe. It fits comfortably in
the available RAM (the 629-name version does not). Breadth did not help:

| Candidate | 100-name holdout vs mom | 200-name holdout vs mom | 200-name p1 |
|---|---:|---:|---:|
| Edge weight ridge → PageRank | −0.93% | −1.73% | 0.932 |
| Edge weight LightGBM → PageRank | −0.85% | −1.36% | 0.860 |
| Direct return ridge | +0.45% | −0.65% | 0.903 |
| Direct return LightGBM | +0.23% | +0.25% | 0.402 |

The only 200-name result with a positive holdout is direct LightGBM at
+0.25%/mo (p 0.402, DSR 0.594). It is not significant and not consistent.
Expanding to the full 629-name panel is therefore not a promising use of the
memory refactor: the 200-name check already shows the edge shrinking/reversing.

### What survives

The direct return ridge is the only v2 result with a positive, nominally
significant holdout raw-return edge (+0.45%/mo vs momentum, p 0.047), but it has
negative validation (−0.66%/mo), negative style-neutral alpha (−0.33%/mo,
t −0.79), and a deflated Sharpe of 0.152. It is not a win. Its value is
diagnostic: the **direct graph-feature → return bridge** is more promising than
PageRank, but it needs additional information (sector, supply-chain, news) or a
different universe/horizon before it is likely to be robust.

**Verdict: FAIL.** No v2 candidate clears the gate. The edge-weight target and
the direct bridge are implemented, documented, and reproducible; neither
produces a robust return alpha versus momentum on this sample.
