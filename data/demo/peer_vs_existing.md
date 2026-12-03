# Peer-momentum gap filler versus the existing GSB-2 method

Protocol `peer-vs-existing-v1` · generated 2026-12-03T15:22:46.762328+00:00 · data through 2026-10-02.

**Existing:** rebound top-10 in the 21-session post-GSB-2 hold window, cash otherwise. **Candidate:** replace the cash sleeve with the leader-weighted 21-session return on a downside-conditioned lead-lag graph (`downside__peer_momentum_21`). Top-10, 21-session hold, 20 bps round trip.

## Excess over PIT equal-weight

| Method | mean % / 21d | dev / val / hold % | coverage | t | hit |
|---|---:|---:|---:|---:|---:|
| `existing_gsb_hold` | 0.14 | 0.08 / 0.45 / 0.09 | 0.16 | 0.69 | 0.615 |
| `peer_gap_hold` | 0.45 | 0.24 / 0.80 / 0.77 | 1.00 | 1.31 | 0.568 |
| `peer_only` | 0.37 | 0.20 / 0.58 / 0.68 | 1.00 | 1.28 | 0.553 |
| `peer_at_gsb_hold` | 0.06 | 0.04 / 0.23 / 0.01 | 0.16 | 0.54 | 0.521 |
| `random_gap_hold` | -0.16 | -0.14 / 0.29 / -0.53 | 1.00 | -0.52 | 0.502 |
| `shuffled_gap_hold` | -0.04 | -0.09 / 0.21 / -0.09 | 1.00 | -0.11 | 0.511 |
| `ownmom_gap_hold` | -0.04 | -0.49 / 0.22 / 0.96 | 1.00 | -0.11 | 0.519 |
| `always_rebound` | -0.44 | -0.34 / 0.14 / -1.14 | 1.00 | -1.02 | 0.458 |

## Head-to-head

| Comparison | mean difference % | 95% CI |
|---|---:|---:|
| peer_gap_hold − existing_gsb_hold | 0.31 | (0.00, 0.63) |
| peer_gap_hold − random_gap_hold | 0.61 | (0.19, 1.05) |
| peer_gap_hold − shuffled_gap_hold | 0.49 | (0.12, 0.87) |
| peer_gap_hold − ownmom_gap_hold | 0.50 | (-0.12, 1.01) |
| peer_at_gsb_hold − existing_gsb_hold | -0.08 | (-0.25, 0.10) |

## Absolute strategy stats (non-overlapping 25-session grid, approximate)

Cash earns 0%; this is a deployment comparison, not an alpha claim.

| Method | annual return % | annual vol % | Sharpe | avg maxDD % |
|---|---:|---:|---:|---:|
| `existing_gsb_hold` | 3.31 | 12.64 | 0.36 | -25.77 |
| `peer_gap_hold` | 15.09 | 21.05 | 0.79 | -29.72 |
| `random_gap_hold` | 8.9 | 17.98 | 0.6 | -28.18 |
| `peer_only` | 14.64 | 19.21 | 0.83 | -26.01 |

## Rule audit

- Weekly dates: 613.
- GSB-2 hold dates: 96; peer gap dates: 517.
- On GSB hold dates the combined and existing series are identical; max absolute difference: 0.0.
- Gap dates with a zero return: 0.

## Signal quality

The base cell's cross-sectional IC is +0.014 (t 3.24), the basket's average dollar-volume percentile is 0.50 and its beta is 1.01, so the sign is not a size or market-beta exposure. It survives a 50 bps round trip at +0.107%/mo. The shuffled-score placebo is negative (−0.16%/mo) and the own-momentum control is negative (−0.20%/mo), so the graph mapping and the leader spillover matter.

## Read

The existing GSB-hold method earns **0.14%/mo** (t 0.69). The peer gap filler raises it to **0.45%/mo** (t 1.31), a paired difference of **0.31%** (95% CI 0.00 to 0.63). It also beats the random gap filler by 0.61% (CI 0.19 to 1.05) and the shuffled-score placebo by 0.49% (CI 0.12 to 0.87). The improvement over the existing method is positive, but the CI lower bound is essentially zero (0.002); treat it as a weak sign. Peer momentum used *at* GSB events is not better than rebound, so it is a gap-filler only.
