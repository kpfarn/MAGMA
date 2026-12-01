# When does peer momentum win?

Protocol `peer-conditional-v1` · generated 2026-11-26T18:17:46.601397+00:00 · data through 2026-10-02.

**Exploratory.** Weekly 21-session observations overlap. These are conditional descriptions, not a new validated rule. The peer sleeve is active on gap dates; GSB-2 hold dates use rebound.

Gap dates: 517 · GSB-2 hold dates: 96.

## Peer minus SPY on gap dates

| Condition | n | Mean excess / 21d | Hit vs SPY |
|---|---:|---:|---:|
| SPY above 200d | 454 | +0.13% | 50% |
| SPY below 200d | 63 | +1.87% | 54% |
| VIX <15 | 207 | +0.02% | 50% |
| VIX 15-20 | 181 | +0.03% | 47% |
| VIX 20-25 | 80 | +0.56% | 54% |
| VIX 25-30 | 27 | +1.73% | 48% |
| VIX >=30 | 22 | +3.38% | 64% |
| Drawdown <-20% | 7 | +0.62% | 57% |
| Drawdown -20 to -10% | 36 | +2.51% | 50% |
| Drawdown -10 to -5% | 56 | -0.22% | 48% |
| Drawdown >-5% | 418 | +0.22% | 50% |
| SPY 63d positive | 413 | +0.17% | 50% |
| SPY 63d negative | 104 | +1.01% | 50% |
| up & VIX<20 | 382 | +0.00% | 48% |
| up & VIX>=20 | 72 | +0.78% | 56% |
| down & VIX<25 | 27 | +1.82% | 63% |
| down & VIX>=25 | 36 | +1.90% | 47% |

## By year

| Year | n | Mean excess / 21d | Hit vs SPY |
|---|---:|---:|---:|
| 2014 | 22 | +0.12% | 59% |
| 2015 | 39 | +0.84% | 62% |
| 2016 | 44 | +0.06% | 46% |
| 2017 | 51 | -0.08% | 43% |
| 2018 | 46 | -0.33% | 46% |
| 2019 | 32 | +0.07% | 50% |
| 2020 | 25 | +3.53% | 76% |
| 2021 | 50 | -0.56% | 36% |
| 2022 | 36 | +0.77% | 44% |
| 2023 | 45 | -0.20% | 42% |
| 2024 | 51 | -0.78% | 45% |
| 2025 | 38 | +1.56% | 63% |
| 2026 | 38 | +1.46% | 63% |

## Tertiary allocation test

Ten thousand dollars, GSB-2 hold unchanged, only the gap sleeve varied:

| Gap rule | Mean final | Range | Mean / 21d | CAGR |
|---|---:|---:|---:|---:|
| `peer` | $57,306 | $35,748–81,286 | +1.63% | 15.43% |
| `calm_spy` | $51,610 | $31,643–84,485 | +1.50% | 14.44% |
| `calm_cash` | $32,011 | $23,466–45,196 | +1.10% | 10.03% |
| `stress_spy` | $41,850 | $20,503–58,640 | +1.30% | 12.48% |
| `peer_spy_50` | $46,901 | $25,828–71,633 | +1.40% | 13.54% |
| `always_spy` | $37,168 | $18,148–60,948 | +1.17% | 11.39% |

`calm_spy` = use SPY when SPY > 200d and VIX < 20, peer otherwise. `stress_spy` = the reverse. The simple calm-regime SPY switch does **not** increase the final dollars; peer's 2025–26 gains occurred in calm conditions.

## Read

- Peer has its strongest edge when SPY is below its 200-day average, VIX is high, or the market is in a drawdown. In calm uptrends its edge over SPY is approximately zero.
- The losing years are 2018, 2021, 2023 and 2024; the winning years are 2020, 2025 and 2026, with smaller wins elsewhere.
- A tertiary sleeve should therefore target the **calm-uptrend** hole with a genuinely different signal, not simply SPY: the blanket `calm_spy` switch lowers the final value.
- Candidate tertiary ideas worth pre-registering: a signal-quality/dispersion gate on peer itself, a secondary GSB-2 (VIX 25) rebound event sleeve, or a sector/momentum sleeve tested only in the calm regime. Do not add all three.
