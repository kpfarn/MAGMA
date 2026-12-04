# Peer-momentum gap filler versus the existing GSB-2 method

Protocol `peer-vs-existing-v1` · generated 2026-12-04T16:44:10.365631+00:00 · data through 2026-10-23.

**Existing:** rebound top-10 in the 21-session post-GSB-2 hold window, cash otherwise. **Candidate:** replace the cash sleeve with the leader-weighted 21-session return on a downside-conditioned lead-lag graph (`downside__peer_momentum_21`). Top-10, 21-session hold, 20 bps round trip.

## Excess over PIT equal-weight

| Method | mean % / 21d | dev / val / hold % | coverage | t | hit |
|---|---:|---:|---:|---:|---:|
| `existing_gsb_hold` | 0.16 | 0.11 / 0.44 / 0.09 | 0.16 | 0.76 | 0.604 |
| `peer_gap_hold` | 0.43 | 0.15 / 1.02 / 0.75 | 1.00 | 1.27 | 0.56 |
| `peer_only` | 0.33 | 0.05 / 0.91 / 0.67 | 1.00 | 1.16 | 0.549 |
| `peer_at_gsb_hold` | 0.06 | 0.01 / 0.32 / 0.01 | 0.16 | 0.56 | 0.531 |
| `random_gap_hold` | -0.10 | -0.14 / 0.46 / -0.38 | 1.00 | -0.33 | 0.523 |
| `shuffled_gap_hold` | 0.01 | -0.07 / 0.06 / 0.15 | 1.00 | 0.04 | 0.524 |
| `ownmom_gap_hold` | -0.09 | -0.49 / 0.09 / 0.84 | 1.00 | -0.19 | 0.511 |
| `always_rebound` | -0.41 | -0.36 / 0.18 / -0.96 | 1.00 | -1.0 | 0.466 |

## Head-to-head

| Comparison | mean difference % | 95% CI |
|---|---:|---:|
| peer_gap_hold − existing_gsb_hold | 0.27 | (-0.00, 0.57) |
| peer_gap_hold − random_gap_hold | 0.53 | (0.17, 0.96) |
| peer_gap_hold − shuffled_gap_hold | 0.43 | (0.10, 0.78) |
| peer_gap_hold − ownmom_gap_hold | 0.52 | (-0.12, 1.08) |
| peer_at_gsb_hold − existing_gsb_hold | -0.10 | (-0.27, 0.07) |

## Absolute strategy stats (non-overlapping 25-session grid, approximate)

Cash earns 0%; this is a deployment comparison, not an alpha claim.

| Method | annual return % | annual vol % | Sharpe | avg maxDD % |
|---|---:|---:|---:|---:|
| `existing_gsb_hold` | 3.5 | 12.57 | 0.38 | -25.3 |
| `peer_gap_hold` | 14.92 | 20.53 | 0.8 | -30.3 |
| `random_gap_hold` | 9.56 | 17.97 | 0.63 | -28.94 |
| `peer_only` | 14.22 | 18.83 | 0.82 | -27.06 |

## Rule audit

- Weekly dates: 616.
- GSB-2 hold dates: 96; peer gap dates: 520.
- On GSB hold dates the combined and existing series are identical; max absolute difference: 0.0.
- Gap dates with a zero return: 0.

## Signal quality

The base cell's cross-sectional IC is +0.014 (t 3.24), the basket's average dollar-volume percentile is 0.50 and its beta is 1.01, so the sign is not a size or market-beta exposure. It survives a 50 bps round trip at +0.107%/mo. The shuffled-score placebo is negative (−0.16%/mo) and the own-momentum control is negative (−0.20%/mo), so the graph mapping and the leader spillover matter.

## Read

The existing GSB-hold method earns **0.16%/mo** (t 0.76). The peer gap filler raises it to **0.43%/mo** (t 1.27), a paired difference of **0.27%** (95% CI -0.00 to 0.57). It also beats the random gap filler by 0.53% (CI 0.17 to 0.96) and the shuffled-score placebo by 0.43% (CI 0.10 to 0.78). The improvement over the existing method is positive but the 95% CI still includes zero (-0.00 to 0.57). Peer momentum used *at* GSB events is not better than rebound, so it is a gap-filler only.
