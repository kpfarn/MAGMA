# Future-link research sandbox protocol

**Protocol:** `head-sandbox-v1`  
**Status:** Pre-registered before the sandbox variants were scored. This governs
historical method development only. It does **not** change the locked
`three-head-forward-v4` ledger in `HEAD_PIT_PROTOCOL.md`.

## Why this exists

The prospective v4 ledger is frozen and has one pending signal. The historical
146-fold report (`head_pit_eval.md`) already shows that future link is close to
momentum and that resilience is a risk head. Re-tuning against those same folds
would manufacture a false winner. This sandbox makes the selection rule explicit
and counts every trial.

## Frozen data split

| Split | Start | End | Use |
|---|---|---|---|
| Development | 2014-08-01 | 2021-12-31 | Idea development and variant screening |
| Validation | 2022-01-01 | 2023-12-31 | One robustness check; no new variants |
| Holdout | 2024-01-01 | 2026-09-11 | Single readout for the selected candidate |

Rules:

1. Candidates may be compared on development and validation.
2. Pre-registered candidates may be read on the holdout together as a rejection
   screen. Promotion still requires a candidate to pass every gate check on its
   own; reading several candidates is counted in the trial ledger and deflated
   Sharpe, not waved through.
3. A changed variant is a new trial and must be logged. Do not re-run a
   candidate after changing it and then call the result the same hypothesis.
4. The split is date-based, not fold-index-based, so all reports use the same
   calendar windows.

## Pre-registered hypotheses

- **H1 — Link weights carry information.** The probability-weighted expected
  PageRank signal (`future_link_expected`) has incremental net excess versus
  momentum after style adjustment.
- **H2 — Future link is not just momentum.** A future-link score residualized on
  the 126-day skip-21 momentum score still has incremental net excess. If it
  does not, the graph is repackaging momentum.
- **H3 — Formation-aware node model.** Adding firm characteristics to the link
  formation model improves holdout incremental alpha. (Registered here; not
  implemented in the first sandbox pass.)

**Implementation status:** H1 is scored. H2 is implemented as
`future_link_momentum_resid` / `future_link_expected_momentum_resid` but requires
a rebuilt market panel (`make pit-universe && make prices && make panel`) to
score; the thin checkout used for the first pass only has the saved aggregate
records. H3 is registered only.

## Gate for promotion

A candidate is promoted only if **all** of the following hold on the holdout:

| Check | Threshold |
|---|---|
| Incremental net excess vs momentum | ≥ **+0.30%/mo** |
| One-sided p-value on that difference | **< 0.05** |
| Deflated Sharpe probability | ≥ **0.95** |
| Style-neutral alpha (market, momentum, low-vol, low-downside) | positive, t ≥ **1.645** |
| Sign consistency | positive in development and validation |
| 200-name cohort | incremental vs momentum ≥ 0 |

Costs are 10 bps per dollar of long-side turnover. Size and value factors are
not available in the current data contract; the alpha is style-neutral on the
available price-based factors only.

Passing the gate is necessary, not sufficient. Any promoted candidate requires a
**new** prospective protocol (v5) and a new ledger. The v4 ledger is never
pooled with sandbox or v5 results.

## Multiple-testing ledger

`data/demo/experiment_log.json` is append-only and records every variant that
has been inspected on historical data, including the original 13 models across
the 100-name, buffer-10, and 200-name cohorts. The deflated Sharpe calculation
uses the number and dispersion of those trial Sharpes. New variants must be
appended before they are interpreted.

## Running

```bash
make sandbox-run   # head_pit_eval.py --sandbox -> data/demo/head_pit_sandbox.json
make sandbox-eval  # sandbox_eval.py -> data/demo/sandbox_eval.{md,json}
```

The sandbox run does not overwrite `head_pit_eval.{json,md,csv}` and does not
touch `head_pit_forward_v4.json`.

## Signal/selection search

`method_search.py` evaluates a fixed family of signal and selection tweaks from
one per-fold score dump:

- the two future-link variants,
- their momentum residuals (H2),
- 0.1-step blends of expected PageRank with momentum,
- a residual-plus-momentum blend.

The search selects on **development and validation only**, using incremental net
excess versus momentum. The holdout is then read once for the selected candidate.
`make method-search` performs both the score dump and the search.

Rules:

1. Every candidate is appended to `experiment_log.json` and counted in the
   deflated Sharpe, even if it loses.
2. A candidate that only wins after repeated holdout peeking is not a discovery;
   the holdout has become training data. Report it as exploratory.
3. The architecture stays fixed: 21-session horizon, equal-weight top 20,
   10 bps long-side cost, same graph and link models.
4. Passing this search is necessary but still requires the 200-name cohort and a
   new prospective protocol.
