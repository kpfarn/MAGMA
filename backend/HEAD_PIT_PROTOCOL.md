# Prospective three-head test protocol

**Protocol:** `three-head-forward-v4`  
**Status:** Lock these settings before the first score is recorded. The ledger
stores a SHA-256 hash of the configuration and refuses changed settings.

## Frozen design

- **Universe:** up to 100 then-current S&P 500 members, ranked by trailing
  126-session adjusted-close × reported-volume proxy; require 126 complete
  return observations.
- **Graph:** trailing 126 sessions; `max_lag=3`, `top_k=3`, `min_t=2.5`,
  `margin=0.05`.
- **Schedule and target:** predictions at least 21 trading sessions apart;
  settle against 21 sessions strictly after the UTC date the signal was
  recorded. Skip new signals until the previous 21-session window settles.
- **Future link:** train only on completed, exactly 21-session graph transitions.
  The prospective signal uses only transitions available at that signal date.
- **Risk targets:** realized volatility, maximum drawdown, and negative-return
  frequency are separate outcomes. Do not treat a volatility result as evidence
  of drawdown protection.
- **Simple benchmarks:** 126-session momentum excluding the most recent 21
  sessions, trailing low volatility, and trailing low downside frequency.
- **Portfolios/costs:** equal-weight top 20 versus bottom 20; report gross and
  net spread at 10 and 25 bps per traded dollar. Borrow, impact, and tax costs
  are not represented.
- **No ensemble or weight selection** during this test.

## Decision rules

Do not call the result conclusive until at least **60 non-overlapping signals**
have settled (five years at the planned schedule). This is a floor, not a
guarantee of adequate power. Report 12-signal moving-block intervals and apply Holm correction
across the three predeclared primary claims:

1. **Future-link return:** net top-minus-bottom spread at 10 bps exceeds the
   momentum baseline, with Holm-adjusted evidence. The 25-bps result is a cost
   robustness check, not a tuning opportunity.
2. **Resilience:** volatility-risk IC exceeds the trailing low-volatility
   baseline, and drawdown-improvement IC is non-inferior to **−0.01**. Failure
   on the drawdown guard prevents a broad risk-protection claim.
3. **Diffusion:** downside spread exceeds the trailing low-downside-frequency
   baseline, with Holm-adjusted evidence.

Failure to meet a rule is an inconclusive/negative result, not a reason to
change the score or threshold inside this ledger. A changed model, cohort,
target, or protocol version requires a new ledger and a new prospective period.

## Running and limitations

Refresh `data/raw` and the canonical panel, then run `make heads-forward`.
Signals are immutable once written; the command settles them only when the
full target window is present. The panel must be no more than seven calendar
days stale when a signal is recorded.

The initial v3 pilot signal is kept in its own file but excluded from v4
confirmatory results because it did not explicitly anchor labels to the time
the score was recorded.

This protocol does not repair the adjusted-close/reported-volume split-scaling
limitation or missing-price coverage. It is a prospective test of the frozen
implementation, not a guarantee of investability. Keep the current historical
report separate from this ledger; it is exploratory and must not be pooled into
the confirmatory result.
