# Sleeve, sizing and forward-ledger lab

Protocol `sleeve-lab-v1` · generated 2026-11-29T23:14:09+00:00 · data through 2026-10-02.

The baseline is the final 2007+ method ($71,156). All portfolio rows use the same five non-overlapping weekly offsets and 20 bps round trip. The `no 2026` and `no 2025–26` columns replace those returns with the peer sleeve, matching the existing report convention.

## Portfolio experiments

| Variant | Final $10k | Δ vs base | Sharpe | MaxDD | No 2026 | No 2025–26 | Note |
|---|---:|---:|---:|---:|---:|---:|---|
| switch L2 + vol target 18%, cap 1.5 | $136,684 | +65,528 | 1.29 | -25.3% | $132,938 | $121,979 | combined sleeve momentum and moderate leverage |
| switch: trailing 2-period winner | $106,475 | +35,319 | 1.16 | -26.3% | $102,604 | $99,637 | use the sleeve with the stronger trailing return |
| switch: trailing 1-period winner | $102,484 | +31,328 | 1.13 | -27.0% | $103,167 | $95,931 | use the sleeve with the stronger trailing return |
| switch: trailing 3-period winner | $88,890 | +17,734 | 1.07 | -26.4% | $87,702 | $86,339 | use the sleeve with the stronger trailing return |
| size: vol target 21%, cap 1.5 | $87,014 | +15,858 | 1.00 | -31.7% | $86,513 | $81,042 | 6-period trailing vol; leverage capped at 1.5 |
| switch: trailing 4-period winner | $83,834 | +12,678 | 1.04 | -26.6% | $82,498 | $80,076 | use the sleeve with the stronger trailing return |
| switch L2 + vol target 18%, cap 1.0 | $79,553 | +8,397 | 1.27 | -20.3% | $79,847 | $80,214 | combined sleeve momentum and no-leverage vol scaling |
| size: vol target 18%, cap 1.5 | $75,060 | +3,904 | 1.01 | -29.6% | $76,378 | $73,189 | 6-period trailing vol; leverage capped at 1.5 |
| gap: risk-cap, disp<0.7 | $74,848 | +3,693 | 0.98 | -29.3% | $72,713 | $71,727 | more momentum when peer dispersion is below the threshold |
| baseline | $71,156 | +0 | 0.94 | -29.5% | $69,911 | $68,399 | method baseline |
| gap: risk-cap, disp<0.5 | $70,897 | -259 | 0.95 | -29.5% | $69,675 | $69,345 | more momentum when peer dispersion is below the threshold |
| gap: 90% final + 10% peer | $69,681 | -1,475 | 0.94 | -29.5% | $68,592 | $67,331 | combine the method baseline with peer |
| gap: risk-cap, disp<0.6 | $69,030 | -2,126 | 0.94 | -29.3% | $68,915 | $69,212 | more momentum when peer dispersion is below the threshold |
| gap: 80% final + 20% peer | $68,236 | -2,920 | 0.94 | -29.5% | $67,294 | $66,261 | combine the method baseline with peer |
| gap: 70% final + 30% peer | $66,819 | -4,337 | 0.93 | -29.5% | $66,018 | $65,189 | combine the method baseline with peer |
| size: vol target 18%, cap 1.5 | $63,904 | -7,252 | 0.97 | -29.1% | $67,080 | $63,163 | 12-period trailing vol; leverage capped at 1.5 |
| size: vol target 18%, cap 1.0 | $53,549 | -17,607 | 1.01 | -23.2% | $55,415 | $56,469 | 6-period trailing vol; leverage capped at 1.0 |

## Gap sleeve: new stock-level variants

All rows use the calm + low-dispersion gate and otherwise peer. None beats the production risk-adjusted, sector-capped momentum sleeve.

| Variant | Final $10k | Δ vs base | Sharpe | MaxDD |
|---|---:|---:|---:|---:|
| `momentum_top15_net` | $69,048 | -2,108 | 0.92 | -29.8% |
| `momentum_risk_long_cap_ivol_net` | $66,416 | -4,740 | 0.93 | -29.5% |
| `momentum_lowbeta_net` | $64,312 | -6,844 | 0.92 | -29.5% |
| `momentum_resid_cap_net` | $64,121 | -7,035 | 0.88 | -31.0% |
| `momentum_top5_net` | $64,049 | -7,107 | 0.90 | -30.1% |
| `peer_ivol_net` | $59,637 | -11,519 | 0.89 | -29.8% |
| `momentum_52w_cap_net` | $59,143 | -12,013 | 0.87 | -30.3% |
| `peer_neutral_net` | $57,579 | -13,577 | 0.87 | -30.5% |
| `peer_top5_net` | $55,957 | -15,199 | 0.83 | -31.6% |
| `peer_top15_net` | $55,119 | -16,037 | 0.86 | -29.9% |

## Sleeve-momentum switch: split read and costs

| Rule | Dev $10k | Dev Sharpe | Val $10k | Val Sharpe | Hold $10k | Hold Sharpe |
|---|---:|---:|---:|---:|---:|---:|
| baseline | $24,362 | 0.81 | $14,897 | 0.77 | $19,539 | 1.62 |
| switch L2 | $30,105 | 0.99 | $17,525 | 1.12 | $20,452 | 1.75 |
| switch L2 + vol 18% cap 1.0 | $26,438 | 1.17 | $16,074 | 1.12 | $18,618 | 1.73 |

Switch L2 cost check: full $106,475 · 30 bps/period $74,118 · 50 bps on switch $93,964.

## Event sleeve

| Variant | N | Mean 21d | Excess SPY | Hit | Episode t | Holdout excess | Beta |
|---|---:|---:|---:|---:|---:|---:|---:|
| `base` | 35 | +4.7% | +3.2% | 77% | 5.10 | +1.0% | 1.11 |
| `top5` | 35 | +5.5% | +4.0% | 77% | 5.45 | +4.4% | 1.18 |
| `plus_52w` | 35 | +5.2% | +3.6% | 86% | 5.63 | +2.3% | 0.99 |
| `no_above20` | 35 | +5.6% | +4.0% | 71% | 4.99 | +2.0% | 1.21 |

## Forward ledger

- Ledger: 1 snapshots, 0 settled, 1 pending.
- Current state: `gap_peer` · picks: DIS, SCHW, SYK, TGT, APP, ADP, MCD, ORCL, LIN, AAPL.

Walk-forward replay from 2025-07-01 (67 settled, 4 pending):

| Sleeve | n | Mean 21d | Hit |
|---|---:|---:|---:|
| `candidate` | 67 | +2.94% | 0.69 |
| `existing` | 67 | +0.46% | 0.10 |
| `coskew` | 67 | +2.26% | 0.70 |
| `random` | 67 | +1.62% | 0.60 |
| `shuffled` | 67 | +1.17% | 0.63 |
| `ownmom` | 67 | +2.84% | 0.66 |
| `peer_at_gsb` | 67 | +0.41% | 0.10 |

Candidate minus existing: **+2.48%** across 67 settled observations (39 positive).

## Read

The largest portfolio gain is `switch L2 + vol target 18%, cap 1.5` at $136,684 (+65,528 vs baseline), but the holdout and cost columns are the real test. The sleeve-momentum switch is the strongest in-sample candidate; it survives the 2026 and 2025–26 cuts, its verification battery passes the deflated-Sharpe and block-bootstrap checks (see switch_verify.md), but its holdout gain is small and a one-period delay collapses it. Volatility targeting improves Sharpe without needing a new signal, but it lowers the absolute final value unless modest leverage is allowed. The gap-sleeve stock variants (inverse vol, 52-week high, residual momentum, low beta, sector-neutral, top-N) all underperform the current risk-adjusted, sector-capped momentum sleeve. The event sleeve's best candidates are top-5 and 52-week-high proximity, but both are based on 35 events. No forward-ledger observation has settled; the 2025-07 replay is strong versus cash/random but only matches plain own momentum, so the peer graph's recent incremental value is small.

## Caveats

- The weekly grid is a 21-session-return panel, not daily mark-to-market; vol and Sharpe are annualized with 12 periods per year.
- The event sleeve has 35 events and five holdout events; top-5 and 52-week-high variants are candidates, not promotions.
- The forward ledger has no settled observations yet. The 2025-07 replay is a sanity check, not a clean prospective test.
- 20 bps round trip is the repo convention. For the switching strategy, 50 bps on switch dates cuts the final value materially.
