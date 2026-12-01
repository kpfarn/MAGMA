# Risk-controlled switch — 0.5% margin + 18% vol target

Protocol `production-v2` · generated 2026-11-29T23:15:28+00:00 · data through 2026-10-02.

The event sleeve is unchanged. Only the gap allocation changes.

## Headline

| Method | Final $10k | Total | CAGR | Sharpe | Avg maxDD | Worst-offset DD |
|---|---:|---:|---:|---:|---:|---:|
| Method baseline | $71,156 | +611.6% | 17.5% | 0.87 | -29.5% | -53.9% |
| Return-max switch | $106,475 | +964.8% | 21.5% | 1.06 | -26.3% | -53.9% |
| Risk-controlled switch (no leverage) | $78,973 | +689.7% | 18.5% | 1.16 | -21.0% | -26.5% |

Mean return per 21 sessions is essentially identical to the method baseline (+1.78% for both). The risk-controlled switch's higher final value comes from lower volatility and better compounding, not from a higher average return.

## Fama-French 5 + momentum

OLS on 21-session production-v2 returns; n=608, R²=0.59.

| Term | Beta | t |
|---|---:|---:|
| alpha | +0.008 | +4.43 |
| market | +0.825 | +11.78 |
| size | -0.120 | -1.73 |
| value | +0.195 | +2.55 |
| profitability | -0.192 | -2.28 |
| investment | +0.077 | +0.73 |
| momentum | -0.053 | -0.92 |

Annualized alpha: **+8.5%**, alpha t +4.43.

## Robustness cuts

- Without 2026: $78,636, Sharpe 1.14.
- Without 2025–26: $78,011, Sharpe 1.14.
- 2024–2026 holdout: $19,323, Sharpe 1.69.
- 50 bps: $54,958.
- 100 bps: $29,962.
- One-period delay: $59,054.

## No-leverage alternatives

All rows use no leverage. The risk-controlled switch is the 0.5%-margin, 18% vol-target version.

| Method | Final $10k | Total | CAGR | Sharpe | Avg maxDD | Worst-offset DD | Holdout $10k | 50 bps $10k |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Method baseline | $71,156 | +611.6% | 17.5% | 0.87 | -29.5% | -53.9% | $19,539 | $49,475 |
| Return-max switch | $106,475 | +964.8% | 21.5% | 1.06 | -26.3% | -53.9% | $20,452 | $74,118 |
| Risk-controlled switch (no leverage) | $78,973 | +689.7% | 18.5% | 1.16 | -21.0% | -26.5% | $19,323 | $54,958 |
| 50% Return-max switch / 50% Method baseline | $87,495 | +774.9% | 19.5% | 0.98 | -27.7% | -53.9% | $19,992 | $60,873 |
| 60% Return-max switch / 40% Method baseline | $91,074 | +810.7% | 19.9% | 1.00 | -27.4% | -53.9% | $20,084 | $63,370 |
| 75% Return-max switch / 25% Method baseline | $96,644 | +866.4% | 20.5% | 1.02 | -26.9% | -53.9% | $20,221 | $67,257 |
| inverse-vol risk parity (Return-max switch / Method baseline) | $89,321 | +793.2% | 19.7% | 0.98 | -27.5% | -53.9% | $19,995 | $62,148 |

The absolute-return and holdout leader is the return-max switch. The risk-adjusted leader is the risk-controlled switch (best Sharpe and worst-offset drawdown). The 75/25 blend is a partial-exposure alternative with more upside than the risk-controlled switch, not a return improvement over the return-max switch.

## Parameter neighborhood

| Margin | Vol target | Cap | Final $10k | Sharpe | Avg maxDD | Worst-offset DD |
|---|---:|---:|---:|---:|---:|---:|
| 0.0% | 15% | 1.00 | $70,251 | 1.17 | -18.9% | -23.1% |
| 0.0% | 18% | 1.00 | $79,553 | 1.16 | -20.3% | -26.5% |
| 0.5% | 15% | 1.00 | $69,549 | 1.16 | -19.6% | -23.1% |
| 0.5% | 18% | 1.00 | $78,973 | 1.16 | -21.0% | -26.5% |
| 1.0% | 15% | 1.00 | $69,418 | 1.16 | -19.6% | -23.1% |
| 0.0% | 21% | 1.00 | $86,383 | 1.16 | -21.3% | -30.9% |
| 1.0% | 18% | 1.00 | $78,069 | 1.15 | -21.0% | -26.5% |
| 0.5% | 21% | 1.00 | $86,083 | 1.15 | -22.0% | -30.9% |
| 1.0% | 21% | 1.00 | $84,749 | 1.14 | -22.0% | -30.9% |

## Read

The risk-controlled switch is the 0.5%-margin switch with an 18% 6-period volatility target with no leverage. It is $78,973 on $10k, +689.7% total, 18.5%/yr, Sharpe 1.16, avg maxDD -21.0%, worst-offset maxDD -26.5%. This is a risk-controlled version of the return-max switch, not a new sleeve. The return-max switch remains the research upper bound. The risk-controlled switch also holds up in the same Fama-French 5 + momentum regression: alpha +8.5%/yr, t +4.43, market beta 0.82, value beta 0.20. It is the recommended default because it improves Sharpe, both drawdown reads and delay robustness at a small return cost. For a no-leverage alternative with more upside, the 75/25 return-max/momentum-peer blend is a partial-exposure compromise: higher return and holdout than the risk-controlled switch, but lower Sharpe and it does not beat the return-max switch in-sample.

## Caveats

- The risk-controlled switch uses no leverage; the volatility target only scales down.
- The return-max switch remains the research upper bound.
- This is still historical; the forward ledger is the clean test.
