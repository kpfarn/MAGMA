# Siamese ranking research: results and next steps

**Current status:** a reproducible top-decile *identification* signal exists in
the historical folds. A tradable return edge has **not** been established. The
next valid test is the frozen prospective ledger described below; historical
periods are not to be mined further for promotion.

## What has been tested

### 1. Scalar RankNet baseline

`siamese_ranker.py` scores each name independently with a shared MLP and trains
the score difference with pairwise logistic loss. The original seven inputs are
point-in-time percentile ranks: momentum, volatility, downside frequency,
expected future-link PageRank, PageRank, resilience, and diffusion.

Across ten initializations, the original setup averaged 0.492 validation pair
accuracy and trailed the momentum top-20 portfolio by 1.24% per month. Report:
[`data/demo/siamese_ranker_robustness.md`](../data/demo/siamese_ranker_robustness.md).

### 2. Pair-conditioned architecture capacity

`siamese_pairwise.py` adds a shared item encoder and an antisymmetric comparator
over embedding difference, absolute difference, and product. On three
held-out-item cyclic-preference tests, it reached 1.000 pair accuracy; scalar
RankNet averaged 0.503. This establishes representational capacity, not market
predictability. Unit tests also check pair reversal and a finite-difference
gradient direction.

### 3. Matched-budget market comparison

The pair-conditioned model and scalar RankNet were compared with matched folds,
pair samples, epochs, widths, optimizer budgets, and ten paired seeds across 122
prequential folds (2016–2026). The pair model averaged 0.501 pair accuracy
versus 0.493 for scalar RankNet. Its net return difference was +0.08%/month
versus scalar (95% six-fold block CI −0.13% to +0.31%) and −0.39%/month versus
momentum (CI −0.88% to +0.05%). This did not establish a portfolio edge. Report:
[`data/demo/siamese_evidence_v1.md`](../data/demo/siamese_evidence_v1.md).

### 4. Portfolio-aware top-decile target

Five pair-label rules were screened on development folds only. The selected
rule trains the comparator to prefer the realized top 10 names over the rest of
the 100-name universe. The selected rule was evaluated prequentially with ten
fixed seeds and was not reselected on validation.

On the 24 validation folds, the ensemble's top-10 contained **21.3%** of the
realized top decile, versus **12.5%** for momentum and **10%** for random
selection. The model-minus-momentum difference was +8.8 percentage points
(95% six-fold block CI +4.7 to +13.2). All ten seeds were above momentum on this
hit-rate metric. On the 33 historical holdout folds, hit rate was 22.6% versus
17.9% for momentum; its interval versus momentum included zero.

This is a **predictive ranking signal**, not proof of alpha. Validation top-10
portfolio return difference was +0.25%/month (CI −1.30% to +1.77%); the
top-20 difference was −0.24%/month (CI −1.37% to +1.08%). The ten-seed ensemble
and long-short variations also failed to establish a return edge. A
development-selected momentum blend chose the pure Siamese score and did not
improve validation returns.

For the fixed ten-seed ensemble, validation top-10 hit rate remained 21.3%
(momentum 12.5%), while the top-10 return difference was +0.36%/month (95% CI
−1.28% to +2.44%) and top-20 was −0.10% (CI −1.44% to +1.22%). Averaging seeds
therefore did not convert the ranking signal into a confirmed portfolio edge.

Reports:
[`data/demo/siamese_top_tail_v1.md`](../data/demo/siamese_top_tail_v1.md) and
[`data/demo/siamese_tail_blend_v1.md`](../data/demo/siamese_tail_blend_v1.md).

## Prospective test now prepared

`siamese_tail_forward.py` implements protocol
`siamese-top-decile-forward-v2`. It recomputes point-in-time inputs from the
refreshed panel, replays all fully matured training folds, averages the ten
pre-specified seed models, and records the top-10 basket beside a same-date
momentum top-10 control. It stores training cutoffs, data/config/code hashes,
scores, baskets, turnover, and settlements in an append-only ledger. A label is
settled only after all 21 sessions are present; pending labels block overlapping
signals. Changed code/config or changed locked training history is rejected.

The first attempt (v1) generated a November 6 score but recorded it on November
11, after subsequent sessions had begun. **It is invalid as a prospective
observation** and is preserved in
`data/demo/siamese_tail_forward_v1.{json,md}` for audit only. It is not settled,
not counted, and is not part of the performance evidence. The v2 runner now
requires a same-calendar-day panel and writes to separate v2 ledger paths.
At the latest check the available panel still ended November 6, so v2 correctly
refused to write a signal; no v2 ledger exists yet.

### Frozen decision gate

Do not change the target, seed set, architecture, costs, or portfolio size after
the first valid v2 signal. Wait for at least **60 non-overlapping settled
signals** before inference. The primary claim is the paired net return
difference of the Siamese top-10 basket versus the same-date momentum top-10 at
10 bps, using a six-signal moving-block interval. Require its 95% CI to be
strictly above zero before calling this tradable alpha. Report the paired
top-decile hit-rate difference and 25 bps sensitivity as secondary checks. If
the gate fails, do not retune against this ledger; any new idea gets a new
protocol and separate ledger.

## Next steps

1. **Refresh data after market close:** `make pit-universe && make prices && make panel`.
2. Confirm the latest panel date is today, then run `make siamese-tail-forward`.
   If stale, the runner exits without writing a signal.
3. After the 21-session outcome matures, refresh the panel and rerun the same
   command. It settles the previous row and records another only when the
   non-overlap rule allows it.
4. Repeat without changing the protocol until 60 valid signals have settled;
   then read the paired report. Do not pool the invalid v1 row or historical
   backtests into this prospective sample.

## Reproduction commands

- `make siamese-architecture` — cyclic capacity test and initial market transfer.
- `make siamese-evidence` — ten-seed, 122-fold matched-budget comparison.
- `make siamese-tail` — development target search and later-fold run.
- `make siamese-tail-confirm` — rerun only the frozen selected target.
- `make siamese-tail-blend` — development-selected momentum overlay.
- `make siamese-tail-forward` — refresh, settle, or record v2 prospective signal.

All statistical intervals above use temporal fold blocks; repeated seeds are
optimization-sensitivity checks, not independent market samples. Historical
validation and holdout periods have prior project exposure, so only the v2
ledger can provide genuinely new out-of-time evidence.
