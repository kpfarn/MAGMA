# Future-link v3: baseline + graph residual stack

**Branch:** `future-link-exp`  
**Implementation:** `backend/future_link_v2.py` (`fl_v3_residual_stack`)  
**Historical report:** `data/demo/future_link_v2_residual_stack.md`  
**Prospective runner:** `backend/future_link_v3_forward.py`

## Architecture

The v2 direct model asks one ridge model to learn both the return baseline and
any incremental value in the graph features. v3 makes that decomposition
explicit:

1. For each completed training fold, fit a cross-sectional linear baseline from
   momentum, low volatility, and low downside frequency.
2. Train a ridge model on that fold's remaining return residual, using graph
   features only (including resilience and graph-weighted neighbour features).
3. At the next date, add the graph residual forecast to a baseline forecast
   formed from the average coefficients of completed folds.

The report also evaluates the **matched baseline-only control**: the same
momentum/defensive fit, same dates, same top-20 construction, but with the graph
residual omitted. Its training folds and baseline predictions are identical to
the stacked model.

Both the graph model and baseline are walk-forward. The point-in-time universe,
21-session target, costs, split dates, and promotion gate are unchanged. This is
an incremental-signal test, not a new portfolio-selection rule.

## Historical ablation result

Run with `make future-link-v3`. On 128 cached 100-name folds, the graph stack
returned **+0.63%/month vs momentum on holdout** (one-sided block-bootstrap
`p = 0.005`). That sounds encouraging until it is compared with the matched
control: baseline-only returned **+1.32%/month vs momentum** on the same holdout.
The graph's paired increment over baseline-only was **−0.68%/month** (95% CI
`−1.28% to −0.13%`; one-sided p for a positive graph increment `0.992`). In this
run, adding the graph made the baseline worse on holdout.

The graph increment was +0.01%/month in development (`p = 0.517`), +0.21% in
validation (`p = 0.291`), and −0.13% across all 128 folds (`p = 0.773`). The
residual-stack candidate still fails promotion: holdout style-neutral alpha
`t = −0.11`, deflated Sharpe `0.221`, and no positive validation edge. The
nominal graph-stack vs momentum result is retrospective and does not establish
that the graph contributes value.

## New locked evaluation

After refreshing the PIT panel, run `make future-link-v3-forward`. The runner
locks the model artifacts and training-cache hash, records both matched baskets,
and settles the paired returns after 21 sessions. It refuses stale panels and
overlapping signals. It withholds inferential claims until 60 non-overlapping
signals have settled. The first matched signal was locked on **2026-11-06**; it
is pending, so there is not yet a prospective performance result. See
`data/demo/future_link_v3_forward.md` for the locked basket and protocol hash.

The historical holdout has already been inspected and the experiment is among
145 logged trials. Do not interpret its nominal p-values as evidence of a
deployable strategy. The prospective ledger is the test that can answer whether
the graph residual adds value on new data.
