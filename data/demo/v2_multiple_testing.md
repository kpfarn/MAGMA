# Risk-controlled switch — multiple testing and cohort replication

Protocol `v2-multiple-testing-v1` · generated 2026-11-29T23:09:38+00:00 · data through 2026-10-02.

## Headline

| Method | Final $10k | Total | CAGR | Sharpe | Avg maxDD | Worst-offset DD | Mean / 21d |
|---|---:|---:|---:|---:|---:|---:|---:|
| Method baseline | $71,156 | +611.6% | 17.5% | 0.87 | -29.5% | -53.9% | +1.78% |
| Risk-controlled switch | $78,973 | +689.7% | 18.5% | 1.16 | -21.0% | -26.5% | +1.78% |

## Formal multiple testing

- Risk-controlled variants inspected: **9** (margin 0/0.5/1%, vol target 15/18/21%, no leverage).
- All switch variants inspected: **105** (96 lookback/margin/confirmation switch variants plus the v2 grid).
- Reality-check observed max excess: **+0.35% per 21d**.
- Reality-check p-value: **0.566** (95th percentile +0.54%).
- Risk-controlled excess over the method baseline: **-0.00% per 21d**, one-sided bootstrap p **0.510**.
- Deflated Sharpe: **1.000** (Sharpe 0.364, expected max 0.094, 105 trials).

## Independent cohort replication: top-100 universe

| Method | Final $10k | Total | CAGR | Sharpe | Avg maxDD | Worst-offset DD |
|---|---:|---:|---:|---:|---:|---:|
| method baseline | $48,299 | +383.0% | 13.8% | 0.72 | -28.3% | -53.9% |
| return-max switch | $74,714 | +647.1% | 18.0% | 0.93 | -25.5% | -53.9% |
| risk-controlled switch | $56,847 | +468.5% | 15.3% | 1.01 | -20.5% | -29.4% |
| SPY same-grid | $37,831 | +278.3% | 11.6% | 0.85 | -23.9% | -28.9% |

Cohort FF5+momentum alpha: **+5.3%/yr** (alpha t +3.06, n=608).

## Read

Formal multiple testing is mixed. Across 105 variants, the max excess is +0.35% per 21d with reality-check p 0.566. The risk-controlled switch's own excess over the method baseline is -0.00% per 21d with one-sided p 0.510; its deflated Sharpe is 1.000. On the independent top-100 cohort, the risk-controlled switch is $56,847 vs $48,299 for the method baseline and $37,831 for SPY same-grid; cohort FF5 alpha is +5.3%/yr (t +3.06). The cohort result supports the mechanism but is weaker; the formal max-statistic screen does not certify the best-of-search claim.

## Caveats

- The reality check bootstraps overlapping 21-session rows; it is a max-statistic screen, not a clean forward test.
- The top-100 cohort is a different universe, but the same time period; it is cohort replication, not time replication.
- Deflated Sharpe and reality check answer different questions; both are reported.
