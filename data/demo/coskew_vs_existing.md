# Coskew gap filler versus the existing GSB-2 method

Protocol `coskew-vs-existing-v1` · generated 2026-11-25T16:44:34.676356+00:00 · data through 2026-10-02.

**The existing method:** hold the 84-session rebound top-10 during the 21-session post-GSB-2 hold window, otherwise hold cash. **The candidate:** replace the cash sleeve with the low-coskew top-10. Both use the same weekly grid, 21-session holds, 20 bps round trip and PIT top-200 universe.

## Excess over PIT equal-weight

| Method | mean % / 21d | dev / val / hold % | coverage | t | hit |
|---|---:|---:|---:|---:|---:|
| `existing_gsb_hold` | 0.14 | 0.08 / 0.45 / 0.09 | 0.16 | 0.69 | 0.615 |
| `coskew_gap_hold` | 0.34 | 0.44 / 0.08 / 0.24 | 1.00 | 0.94 | 0.555 |
| `existing_gsb_raw` | 0.13 | 0.16 / 0.15 / 0.03 | 0.12 | 0.74 | 0.589 |
| `coskew_gap_raw` | 0.20 | 0.36 / -0.64 / 0.39 | 1.00 | 0.6 | 0.546 |
| `coskew_only` | 0.01 | 0.25 / -0.84 / -0.06 | 1.00 | 0.02 | 0.519 |
| `coskew_at_gsb_hold` | -0.18 | -0.10 / -0.47 / -0.21 | 0.16 | -1.39 | 0.385 |
| `always_rebound` | -0.43 | -0.33 / 0.14 / -1.14 | 1.00 | -1.01 | 0.459 |
| `random_gap_hold` | -0.02 | -0.10 / 0.23 / 0.04 | 1.00 | -0.02 | 0.509 |
| `ew_gap_hold` | -0.02 | -0.08 / 0.29 / -0.09 | 1.00 | -0.14 | 0.096 |

## Head-to-head paired differences

Positive means the first method beat the second on the same weekly dates.

| Comparison | mean difference % | 95% CI |
|---|---:|---:|
| coskew_gap_hold − existing_gsb_hold | 0.19 | (-0.23, 0.55) |
| coskew_gap_hold − existing_gsb_raw | 0.21 | (-0.23, 0.58) |
| coskew_gap_hold − always_rebound | 0.77 | (0.07, 1.37) |
| coskew_only − existing_gsb_hold | -0.14 | (-0.67, 0.32) |
| coskew_at_gsb_hold − existing_gsb_hold | -0.33 | (-0.62, -0.06) |
| coskew_gap_hold − random_gap_hold | 0.35 | (-0.13, 0.79) |
| coskew_gap_hold − ew_gap_hold | 0.36 | (-0.06, 0.72) |

## Absolute strategy stats (non-overlapping 25-session grid, approximate)

Cash earns 0%; the table is a deployment comparison, not an alpha claim. The 21-session return series is sampled every 25 sessions to avoid overlap, then averaged across the five offsets.

| Method | annual return % | annual vol % | Sharpe | avg maxDD % | worst maxDD % | hit |
|---|---:|---:|---:|---:|---:|---:|
| `existing_gsb_hold` | 3.31 | 12.64 | 0.36 | -25.77 | -60.81 | 0.697 |
| `coskew_gap_hold` | 14.02 | 19.89 | 0.78 | -28.73 | -54.25 | 0.633 |
| `random_gap_hold` | 10.36 | 18.4 | 0.66 | -30.74 | -63.41 | 0.6 |
| `ew_gap_hold` | 10.44 | 17.49 | 0.68 | -26.54 | -55.07 | 0.63 |
| `coskew_only` | 10.57 | 18.72 | 0.65 | -31.31 | -38.47 | 0.625 |
| `always_rebound` | 4.81 | 22.93 | 0.34 | -35.37 | -59.8 | 0.547 |
| `coskew_at_gsb_hold` | 0.21 | 10.6 | 0.12 | -29.81 | -39.91 | 0.648 |

## Read

The existing GSB-hold rebound method earns **0.14%/mo** net excess over equal-weight (t 0.69). Replacing its cash sleeve with low-coskew raises the mean to **0.34%/mo** (t 0.94), a paired difference of **0.19%** (95% CI -0.23 to 0.55). The improvement is not statistically distinguishable at 95%. Coskew is also worse than rebound when used *at* the GSB events (`coskew_at_gsb_hold` minus existing = -0.33%). So coskew is a candidate gap-filler only, not an event-selector replacement.

The weekly records are cached in `.local/novel_gap_records_v1.pkl`; rebuild them with `make novel-gap`.
