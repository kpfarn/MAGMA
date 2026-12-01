# INVALID — Siamese top-decile backdated lock (audit only)

**Invalid for prospective inference:** the 2026-11-06 signal was recorded on 2026-11-11, after later market sessions had already begun. Retained for audit only; do not settle or count it. Replacement protocol: `siamese-top-decile-forward-v2`.

Protocol `siamese-top-decile-forward-v1`; config SHA-256 `9d911cd05a87fe506e27c47be70340cfb85c84a06001947ad7e56f7d4e9e7092`.
Signals: 1; settled: 0; pending: 1.
Frozen first training cutoff: 2026-09-11.

This append-only test compares the frozen 10-seed top-decile Siamese ensemble with same-date 10-stock momentum. Predictions are locked before the next 21-session return window is settled. At least 60 non-overlapping settled signals are required for inference.

| Signal date | Training through | Status | Siamese / momentum top-10 hit | Net return @10 bps (Siamese / momentum) |
|---|---|---|---:|---:|
| 2026-11-06 | 2026-09-11 | Pending | — | — |

## Paired confirmatory readout

Inference withheld: 0/60 required non-overlapping signals have settled.

No model, target, seed set, cost, or portfolio size may be changed after the first signal. A change requires a new protocol and separate ledger. Market-impact, shorting, and tax costs are excluded; this is a research test, not an investment recommendation.

Refresh price/panel data before every run. The runner refuses stale panels, changed code/config, changed locked training history, and overlapping pending labels.
