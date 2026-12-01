# Sleeve-momentum switch — verification battery

Protocol `switch-verify-v1` · generated 2026-11-29T23:09:29+00:00 · data through 2026-10-02.

Rule: on gap dates, hold peer or risk-adjusted momentum by the stronger trailing two-period return; GSB event dates always use rebound.

## Per-offset read

| Offset | Switch $10k | Baseline $10k | Δ | Switch Sharpe | Baseline Sharpe | Switch DD |
|---|---:|---:|---:|---:|---:|---:|
| 0 | $163,406 | $129,186 | +34,220 | 1.27 | 1.15 | -16.8% |
| 1 | $117,849 | $67,573 | +50,276 | 1.20 | 0.93 | -20.8% |
| 2 | $83,356 | $57,055 | +26,300 | 1.05 | 0.86 | -23.1% |
| 3 | $83,855 | $50,121 | +33,734 | 0.88 | 0.69 | -53.9% |
| 4 | $83,911 | $51,844 | +32,067 | 0.90 | 0.70 | -17.1% |

## Time splits

| Period | Switch $10k | Baseline $10k | Δ | Switch Sharpe | Baseline Sharpe |
|---|---:|---:|---:|---:|---:|
| development 2014–2020 | $30,105 | $24,362 | +5,743 | 0.91 | 0.75 |
| validation 2021–2023 | $17,525 | $14,897 | +2,628 | 1.03 | 0.70 |
| holdout 2024–2026 | $20,452 | $19,539 | +913 | 1.61 | 1.48 |
| recent 2025+ | $17,244 | $16,548 | +695 | 1.74 | 1.58 |
| recent 2025-07+ | $15,676 | $14,483 | +1,193 | 2.27 | 1.81 |

## Yearly difference (switch minus baseline, averaged across offsets)

| Year | Switch | Baseline | Difference |
|---|---:|---:|---:|
| 2014 | +8.7% | +5.0% | +3.7% |
| 2015 | +1.1% | -3.4% | +4.4% |
| 2016 | +31.7% | +22.8% | +8.9% |
| 2017 | +28.0% | +24.9% | +3.0% |
| 2018 | -4.2% | -7.5% | +3.3% |
| 2019 | +37.7% | +33.8% | +3.9% |
| 2020 | +26.2% | +29.0% | -2.9% |
| 2021 | +24.8% | +15.9% | +9.0% |
| 2022 | +11.1% | +0.1% | +11.0% |
| 2023 | +27.6% | +29.7% | -2.1% |
| 2024 | +18.7% | +17.7% | +1.0% |
| 2025 | +32.9% | +31.7% | +1.2% |
| 2026 | +29.2% | +25.6% | +3.6% |

## Parameter grid

30 of 96 lookback/margin/confirmation variants beat the baseline on full-sample final value. The return-max switch is `lookback=2, margin=0, confirm=1`; the risk-controlled switch uses margin 0.5% plus the 18% volatility target.

| Variant | Final $10k | Sharpe | Holdout $10k | Holdout Sharpe |
|---|---:|---:|---:|---:|
| L2 margin 0.0% confirm 1 | $106,475 | 1.06 | $20,452 | 1.61 |
| L2 margin 0.5% confirm 1 | $105,982 | 1.05 | $21,234 | 1.70 |
| L2 margin 1.0% confirm 1 | $104,640 | 1.05 | $20,795 | 1.63 |
| L1 margin 1.0% confirm 1 | $102,579 | 1.03 | $20,558 | 1.59 |
| L1 margin 0.0% confirm 1 | $102,484 | 1.03 | $20,426 | 1.63 |
| L1 margin 0.5% confirm 1 | $99,431 | 1.03 | $20,047 | 1.58 |
| L1 margin 2.0% confirm 1 | $97,685 | 1.00 | $19,688 | 1.49 |
| L2 margin 2.0% confirm 1 | $97,265 | 1.01 | $20,663 | 1.58 |
| L3 margin 1.0% confirm 1 | $94,812 | 1.00 | $18,938 | 1.36 |
| L3 margin 0.5% confirm 1 | $92,402 | 0.99 | $19,001 | 1.37 |
| L3 margin 0.0% confirm 1 | $88,890 | 0.98 | $19,142 | 1.38 |
| L3 margin 2.0% confirm 1 | $88,427 | 0.96 | $18,971 | 1.35 |

## Stationary block bootstrap

1000 resamples, mean block 6 periods. Observed switch-minus-baseline final value: **+35,319**. Bootstrap mean -27,093, 95th percentile -7,431, 99th percentile +56. **p = 0.000**.

## Deflated Sharpe

Switch per-period Sharpe 0.329; expected max under 96 trials 0.199; **DSR 0.996**. The repo's promotion threshold is 0.95.

## Cross-pair and loser placebos

| Pair | Final $10k | Sharpe | Holdout $10k |
|---|---:|---:|---:|
| peer vs momentum | $106,475 | 1.06 | $20,452 |
| momentum vs low-vol | $93,359 | 1.20 | $20,842 |
| momentum vs quality | $100,150 | 1.10 | $18,638 |
| peer vs low-vol | $130,477 | 1.18 | $21,608 |
| final vs peer | $81,329 | 0.92 | $19,965 |
| momentum vs SPY | $89,437 | 1.11 | $19,938 |
| peer vs momentum loser | $23,938 | 0.46 | $14,209 |

## Read

The switch passes the statistical checks: $106,475 vs $71,156 baseline, positive in 11 of 13 years and all five offsets, block-bootstrap p = 0.000, deflated Sharpe 0.996 against a 0.95 gate. The loser placebo loses badly, and the same rule also works on other sleeve pairs, so the mechanism is a general short-horizon sleeve-momentum effect, not a peer-specific artifact. The failure is execution, not significance: a one-period delay and high per-period costs reduce the gain materially. The 0.5% margin variant is slightly more robust on the holdout ($21,234 vs $20,452) with fewer switches. The return-max switch (margin 0) is the research upper bound; the risk-controlled switch is the default (0.5% margin + 18% vol target); the method baseline remains the conservative method of record until the forward ledger settles.

## Caveats

- The switch is a post-hoc rule; the bootstrap and DSR are the best available
  substitutes for a forward test, not a replacement.
- The event sleeve is unchanged; only gap dates are switched.
- The grid counts as trials, and the DSR uses the trial Sharpes.
