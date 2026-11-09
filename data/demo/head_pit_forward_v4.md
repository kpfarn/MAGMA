# Prospective three-head holdout

Protocol: `three-head-forward-v4`; SHA-256 `57b2fb43c1f9bbd644f9ffc72feea982e6e91f408006e724253ed8c824e81e78`.
Locked signals: **1** (0 settled, 1 pending).

This file is append-only at the prediction level. Scores and basket membership are stored before the 21-session outcome window matures; settlements are added only after the full horizon is present in the refreshed panel.

Do not interpret a small number of settlements as evidence. The protocol requires at least 60 non-overlapping signals and corrected uncertainty before any head is considered supported; see `backend/HEAD_PIT_PROTOCOL.md`.

| Signal date | Status | Head | Return IC | Gross top−bottom | Net @ 10 bps | Net @ 25 bps | Downside spread |
|---|---|---|---:|---:|---:|---:|---:|
| 2026-11-03 | Pending | Resilience | — | — | — | — | — |
| 2026-11-03 | Pending | Future link | — | — | — | — | — |
| 2026-11-03 | Pending | Diffusion | — | — | — | — | — |
| 2026-11-03 | Pending | Momentum (126d, skip 21d) | — | — | — | — | — |
| 2026-11-03 | Pending | Low volatility | — | — | — | — | — |
| 2026-11-03 | Pending | Low downside frequency | — | — | — | — | — |

## Frozen test

Universe: up to 100 then-current members selected by the trailing adjusted-close × reported-volume proxy; graph window 126 sessions; 21-session horizon; top/bottom baskets of 20; costs of 10/25 bps per traded dollar.

The 21-session gap rule prevents overlapping prediction horizons. Do not change the config, model, or score definitions during this holdout. If a change is necessary, start a separately named protocol and do not combine results.

Market-impact, borrow, and tax costs are omitted; volume proxy has split-adjustment caveats. This is a research test, not an investment recommendation.

## Confirmatory readout

Only 0 signals have settled; **no inferential conclusion is allowed yet**. The frozen protocol requires at least 60 non-overlapping signals.
