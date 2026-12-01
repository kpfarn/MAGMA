# Future-link v3 prospective: baseline-only vs graph stack

Protocol `future-link-v3-forward-baseline-control-v1`; config SHA-256 `9d0640c4ab7f1b8a2552d69e1276f7c76c1f18abd984dbeeb5114cbf81f55cd5`.
Frozen training cache through 2026-09-11.
Signals: 1; settled: 0; pending: 1.

Both models use the same frozen training data, point-in-time universe, top-20 long-only construction, and turnover-based costs. The baseline-only model is the graph stack with its graph residual omitted.

| Model | Net mean @10 bps | Net mean @25 bps |
|---|---:|---:|
| baseline_only | pending | pending |
| baseline_plus_graph | pending | pending |

## Paired graph increment

Difference is baseline + graph minus baseline-only on the same signal dates. Inference is withheld until at least 60 non-overlapping settled signals.

| Cost | Signals | Mean difference | 95% block-bootstrap CI | p (positive) |
|---:|---:|---:|---:|---:|
| 10 bps | 0 | pending | pending | withheld |
| 25 bps | 0 | pending | pending | withheld |

This ledger is prospective and append-only. A signal is recorded only after the prior 21-session outcome is complete; the model artifacts and training cache hash are locked at the first signal. Fewer than 60 signals are descriptive only.

| Signal date | Baseline-only top 20 | Baseline + graph top 20 | Status |
|---|---|---|---|
| 2026-11-06 | MRNA, MRVL, DELL, SNDK, LITE, COHR, SMCI, HPE, TER, AMD, STX, NOW, WDC, CRWD, DDOG, AMAT, PANW, INTC, GLW, HOOD | MRNA, DELL, NOW, SNDK, HPE, MRVL, SMCI, AMD, TER, COHR, STX, LITE, PLTR, WDC, PANW, GLW, CRWD, DDOG, KLAC, ANET | pending |
