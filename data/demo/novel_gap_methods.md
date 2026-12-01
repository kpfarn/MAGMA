# Novel gap-filler candidates

Protocol `novel-gap-methods-v1` · generated 2026-11-25T16:54:28.056073+00:00 · data through 2026-11-06.

**Research screen, not a buy list.** Selection is development + validation (2014-08-01 → 2023-12-31); the 2024-2026 holdout has already been inspected by earlier protocols and is reporting-only. Costs are 20 bps round trip. The table is one pre-registered batch of 25 stock ideas and 8 timing ideas, so individual positive cells are weak evidence.

## Stock ideas (top-10, 21-session hold, excess over PIT equal-weight)

`all` is every weekly grid date. `off` is the GSB-2 gap-filler regime (`raw_signal` false). `gsb` is the GSB-2 raw stress state (`raw_signal` true), not only the first entry day. `t` is the average of the five non-overlapping weekly offsets. `vs random` is the paired per-date difference with its 95% block-bootstrap interval.

| Idea | all % | off % | gsb % | dev / val / hold % | t | hit | cov | vs random (CI) | flags |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `max_low` | -0.40 | -0.35 | -0.78 | -0.25 / -0.48 / -0.77 | -1.33 | 0.47 | 1.00 | -0.11 (-0.60, 0.44) | – |
| `ivol_low` | -0.35 | -0.33 | -0.50 | -0.18 / -0.21 / -0.93 | -1.46 | 0.47 | 1.00 | -0.06 (-0.46, 0.32) | – |
| `skew_low` | -0.01 | -0.03 | 0.19 | 0.17 / -0.14 / -0.38 | -0.04 | 0.52 | 1.00 | 0.29 (-0.17, 0.76) | – |
| `coskew_low` | 0.01 | 0.09 | -0.60 | 0.25 / -0.84 / -0.06 | 0.02 | 0.52 | 1.00 | 0.30 (-0.21, 0.84) | off+ |
| `amihud_high` | -0.23 | -0.44 | 1.32 | -0.26 / -0.14 / -0.22 | -0.46 | 0.47 | 1.00 | 0.06 (-0.68, 0.84) | – |
| `volume_climax` | -0.29 | -0.32 | -0.08 | -0.29 / 0.20 / -0.66 | -1.02 | 0.50 | 1.00 | 0.00 (-0.33, 0.32) | – |
| `volume_dryup` | -0.54 | -0.54 | -0.55 | -0.43 / -0.76 / -0.67 | -1.79 | 0.49 | 1.00 | -0.25 (-0.67, 0.23) | – |
| `squeeze_breakout` | -0.66 | -0.54 | -1.55 | -0.46 / -0.57 / -1.26 | -2.11 | 0.47 | 0.99 | -0.36 (-0.84, 0.13) | – |
| `high52_volume` | -0.10 | -0.07 | -0.29 | -0.26 / -1.19 / 1.09 | -0.25 | 0.51 | 1.00 | 0.19 (-0.43, 0.89) | – |
| `seasonal_month` | -0.33 | -0.30 | -0.56 | -0.24 / -0.97 / -0.12 | -0.90 | 0.49 | 1.00 | -0.04 (-0.48, 0.53) | – |
| `beta_low` | -0.69 | -0.67 | -0.85 | -0.76 / -0.76 / -0.46 | -1.70 | 0.45 | 1.00 | -0.40 (-1.05, 0.28) | – |
| `downside_beta_low` | -0.76 | -0.77 | -0.65 | -0.65 / -1.03 / -0.85 | -1.87 | 0.44 | 1.00 | -0.46 (-1.11, 0.18) | – |
| `lottery_low` | -0.41 | -0.32 | -1.12 | -0.26 / -0.47 / -0.77 | -1.60 | 0.47 | 1.00 | -0.12 (-0.54, 0.32) | – |
| `overnight_momentum` | -0.18 | -0.19 | -0.12 | -0.01 / -1.16 / 0.07 | -0.39 | 0.50 | 1.00 | 0.12 (-0.52, 0.84) | – |
| `intraday_reversal` | -0.72 | -0.83 | 0.08 | -0.62 / -0.77 / -0.97 | -1.56 | 0.45 | 1.00 | -0.43 (-1.03, 0.18) | – |
| `close_location` | -0.28 | -0.33 | 0.11 | -0.46 / -0.25 / 0.17 | -0.87 | 0.51 | 1.00 | 0.01 (-0.38, 0.49) | – |
| `trend_efficiency` | 0.15 | 0.12 | 0.32 | -0.21 / -0.18 / 1.34 | 0.37 | 0.56 | 1.00 | 0.44 (-0.13, 1.08) | off+ |
| `frog_pan_gradual` | -0.29 | -0.22 | -0.82 | -0.22 / 0.14 / -0.78 | -1.21 | 0.49 | 1.00 | 0.01 (-0.33, 0.37) | – |
| `vpt_momentum` | -0.22 | -0.23 | -0.10 | -0.21 / -0.28 / -0.20 | -0.72 | 0.51 | 1.00 | 0.07 (-0.41, 0.59) | – |
| `rev_vol_scaled` | -0.45 | -0.59 | 0.61 | -0.36 / -0.04 / -0.97 | -1.21 | 0.46 | 1.00 | -0.15 (-0.60, 0.35) | – |
| `rev_lowvol_pair` | -0.32 | -0.33 | -0.27 | -0.31 / -0.38 / -0.28 | -1.26 | 0.45 | 1.00 | -0.03 (-0.43, 0.38) | – |
| `rev_lowmax_pair` | -0.36 | -0.30 | -0.84 | -0.28 / -0.26 / -0.65 | -1.31 | 0.45 | 1.00 | -0.07 (-0.49, 0.38) | – |
| `rev_dispersion_gate` | -0.22 | -0.31 | 0.46 | -0.14 / 0.16 / -0.71 | -0.62 | 0.47 | 0.55 | 0.07 (-0.30, 0.52) | – |
| `rev_breadth_gate` | -0.16 | -0.25 | 0.50 | 0.10 / -0.18 / -0.84 | -0.54 | 0.47 | 0.46 | 0.13 (-0.20, 0.57) | – |
| `rev_credit_gate` | -0.50 | -0.70 | 1.05 | -0.37 / -0.23 / -1.02 | -1.60 | 0.41 | 0.56 | -0.20 (-0.60, 0.27) | – |

## Benchmarks

`ew` is the equal-weight universe with the same 20 bps weekly cost applied, so its mean is the cost drag rather than a gross benchmark.

| Benchmark | all % | off % | gsb % | dev / val / hold % | t |
|---|---:|---:|---:|---:|---:|
| `rebound10` | -0.43 | -0.64 | 1.07 | -0.33 / 0.14 / -1.14 | -1.01 |
| `random10` | -0.29 | -0.32 | -0.14 | -0.37 / -0.35 / -0.05 | -1.33 |
| `ew` | -0.20 | -0.20 | -0.20 | -0.20 / -0.20 / -0.20 | – |

## GSB-2 pairings

`combo_raw` uses the known rebound basket when the GSB-2 stress state is on and the candidate otherwise. `combo_hold` uses rebound for 21 sessions after a GSB-2 entry and the candidate outside those windows. `vs always rebound` is the paired difference; a positive lower bound would mean the gap filler improves the known event basket. The `control_*` rows use random-10 or equal-weight instead of a candidate, so they show how much of any improvement is just from not holding rebound on non-signal dates.

| Combo | mean % | t | dev / val / hold % | vs always rebound (CI) | vs idea alone | vs random control | vs EW control |
|---|---:|---:|---:|---|---:|---:|---:|
| `combo_hold_coskew_low` | 0.34 | 0.94 | 0.44 / 0.08 / 0.24 | 0.77 (0.05, 1.38) | 0.33 | 0.35 | 0.36 |
| `combo_raw_trend_efficiency` | 0.24 | 0.57 | -0.04 / -0.03 / 1.18 | 0.67 (-0.18, 1.47) | 0.09 | 0.39 | 0.28 |
| `combo_hold_trend_efficiency` | 0.21 | 0.52 | -0.24 / 0.54 / 1.21 | 0.65 (-0.20, 1.47) | 0.07 | 0.23 | 0.24 |
| `combo_raw_coskew_low` | 0.20 | 0.60 | 0.36 / -0.64 / 0.39 | 0.64 (-0.10, 1.25) | 0.20 | 0.35 | 0.25 |
| `combo_raw_skew_low` | 0.10 | 0.31 | 0.18 / -0.01 / -0.04 | 0.53 (-0.02, 0.98) | 0.10 | 0.25 | 0.15 |
| `combo_raw_high52_volume` | 0.06 | 0.12 | 0.01 / -0.93 / 0.92 | 0.50 (-0.45, 1.34) | 0.16 | 0.21 | 0.11 |
| `combo_hold_high52_volume` | 0.04 | 0.07 | -0.20 / -0.34 / 0.94 | 0.47 (-0.45, 1.33) | 0.14 | 0.05 | 0.06 |
| `combo_hold_skew_low` | 0.04 | 0.12 | 0.13 / -0.07 / -0.15 | 0.47 (-0.10, 0.90) | 0.04 | 0.05 | 0.06 |
| `combo_hold_overnight_momentum` | 0.01 | -0.00 | 0.14 / -0.50 / 0.05 | 0.45 (-0.36, 1.28) | 0.19 | 0.03 | 0.04 |
| `combo_raw_overnight_momentum` | -0.04 | -0.10 | 0.19 / -0.99 / 0.03 | 0.40 (-0.40, 1.24) | 0.14 | 0.11 | 0.01 |
| `combo_hold_vpt_momentum` | -0.04 | -0.15 | -0.15 / 0.55 / -0.17 | 0.39 (-0.35, 1.08) | 0.17 | -0.03 | -0.02 |
| `combo_raw_frog_pan_gradual` | -0.06 | -0.22 | 0.05 / 0.20 / -0.56 | 0.37 (-0.21, 0.86) | 0.22 | 0.09 | -0.02 |
| `control_hold_random10` | -0.02 | -0.02 | -0.10 / 0.23 / 0.04 | 0.42 (-0.12, 0.82) | – | – | – |
| `control_hold_ew` | -0.02 | -0.14 | -0.08 / 0.29 / -0.09 | 0.41 (-0.08, 0.79) | – | – | – |
| `control_raw_ew` | -0.05 | -0.30 | -0.02 / -0.03 / -0.14 | 0.39 (-0.12, 0.77) | – | – | – |
| `control_raw_random10` | -0.15 | -0.55 | -0.17 / -0.14 / -0.10 | 0.28 (-0.26, 0.69) | – | – | – |

## Timing ideas (weekly grid, 21-session SPY return)

| Idea | entries | coverage | active SPY % | unconditional % | excess % | hit | t |
|---|---:|---:|---:|---:|---:|---:|---:|
| `breadth_thrust` | 201 | 0.33 | 0.62 | 1.17 | -0.56 | 0.66 | -0.95 |
| `credit_impulse` | 249 | 0.41 | 0.85 | 1.17 | -0.32 | 0.68 | -0.65 |
| `absorption_release` | 34 | 0.06 | 1.60 | 1.17 | 0.43 | 0.68 | 0.30 |
| `vix_fear_premium` | 280 | 0.46 | 0.89 | 1.17 | -0.28 | 0.69 | -0.69 |
| `turn_of_month` | 178 | 0.29 | 1.27 | 1.17 | 0.10 | 0.69 | 0.16 |
| `pre_holiday` | 21 | 0.03 | 0.94 | 1.17 | -0.23 | 0.76 | 0.37 |
| `dollar_risk_on` | 195 | 0.32 | 1.39 | 1.17 | 0.22 | 0.73 | 0.45 |
| `rates_easing` | 148 | 0.24 | 1.67 | 1.17 | 0.50 | 0.76 | 0.98 |

## Idea definitions

| Key | Mechanism |
|---|---|
| `max_low` | Low maximum daily return over 63 sessions (avoid lottery-like names). |
| `ivol_low` | Low idiosyncratic volatility versus SPY over 126 sessions. |
| `skew_low` | Low realised skewness over 63 sessions (avoid positively skewed lottery names). |
| `coskew_low` | Low coskewness with SPY over 126 sessions. |
| `amihud_high` | High Amihud illiquidity over 126 sessions (illiquidity premium). |
| `volume_climax` | 21-session reversal plus 5d/63d volume surge, above the 20-day average. |
| `volume_dryup` | Low 5d/63d volume ratio, above the 50-day average, positive 63-day trend. |
| `squeeze_breakout` | Narrow 20-session high-low range plus positive 5-day return, above 20-day average. |
| `high52_volume` | Nearness to the 252-session high confirmed by rising 21d/126d dollar volume. |
| `seasonal_month` | Mean return in the same calendar month over the prior five years. |
| `beta_low` | Low trailing 252-session beta to SPY (betting-against-beta). |
| `downside_beta_low` | Low beta computed only on SPY down days. |
| `lottery_low` | Composite of low MAX, low skew and low idiosyncratic volatility. |
| `overnight_momentum` | High mean overnight (open / prior close) return over 63 sessions. |
| `intraday_reversal` | Low mean intraday (close / open) return over 21 sessions. |
| `close_location` | High mean close location in the daily high-low range over 21 sessions. |
| `trend_efficiency` | High 126-session return per unit of absolute daily movement. |
| `frog_pan_gradual` | Positive 126-session trend with gradual, low-discreteness information flow. |
| `vpt_momentum` | Positive volume-price trend over 63 sessions. |
| `rev_vol_scaled` | 84-session reversal scaled by 63-session volatility, above 20-day average. |
| `rev_lowvol_pair` | Rebound score blended with low idiosyncratic volatility, above 20-day average. |
| `rev_lowmax_pair` | Rebound score blended with low MAX, above 20-day average. |
| `rev_dispersion_gate` | Rebound only when cross-sectional 21-session dispersion is above its 1-year median. |
| `rev_breadth_gate` | Rebound only when the share of names above the 200-day average is in its bottom 40%. |
| `rev_credit_gate` | Rebound only when the HYG/LQD ratio has positive 21-session momentum. |
| `breadth_thrust` | Breadth thrust: 50-day breadth jumps from a low base to above 55%, hold 21 sessions. |
| `credit_impulse` | HYG/LQD 21-session relative momentum positive and SPY above its 20-day average. |
| `absorption_release` | Absorption percentile above 80% but falling over 21 sessions, SPY above 20-day average. |
| `vix_fear_premium` | VIX / 21-day realised volatility above 1.15 and SPY above 20-day average. |
| `turn_of_month` | Last three and first three trading sessions of the calendar month. |
| `pre_holiday` | Trading session immediately before a US market holiday. |
| `dollar_risk_on` | Dollar (UUP) 21-session return negative and SPY above 20-day average. |
| `rates_easing` | Three-month T-bill rate falling over 21 sessions and SPY above 20-day average. |

## Read

- Stock ideas positive in development, validation and holdout: none.
- Stock ideas meeting the full selection/holdout/placebo flag: none.
- Timing ideas with positive active excess over unconditional SPY: `absorption_release`, `turn_of_month`, `dollar_risk_on`, `rates_easing`.
- GSB pairings positive in all three splits: `combo_hold_coskew_low`. `combo_hold_coskew_low` beats the random-10 control by 0.35% (CI -0.12 to 0.82) and the EW control by 0.36% (CI -0.04 to 0.75), so the incremental evidence is marginal.
- Bonferroni threshold for 87 two-sided tests at 5%: |t| ≈ 3.44. Treat anything below that as exploratory.

The gap-filler question is answered by the `off` column and by the combo table. A candidate is only interesting if it is positive in the `off` regime and the combo improves on both the idea alone and the always-rebound baseline. The dedicated lead-lag graph gap-filler test was 0.155%/mo in selection (CI -0.257 to 0.551) and 0.1%/mo in the holdout, so it also fails. These are alternative attempts, not a replacement for the forward ledger.
