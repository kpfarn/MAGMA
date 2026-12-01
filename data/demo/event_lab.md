# Event-sleeve lab — variants around the rebound basket

Protocol `event-lab-v1` · generated 2026-11-27T15:46:44+00:00 · data through 2026-11-24.

Signal dates are fixed at every GSB-2 entry; only the 21-session basket changes. Costs are 20 bps round trip. `episode t` clusters signals less than 120 days apart. The production baseline is `base`.

| Variant | N | Mean | Excess SPY | Hit SPY | Episode t | Dev | Val | Hold | Beta |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `no_above20` | 35 | +5.6% | +4.0% | 71% | 4.99 | +3.9% | +5.9% | +2.0% | 1.21 |
| `top5` | 35 | +5.5% | +4.0% | 77% | 5.45 | +3.7% | +4.5% | +4.4% | 1.18 |
| `plus_52w` | 35 | +5.2% | +3.6% | 86% | 5.63 | +4.1% | +3.0% | +2.3% | 0.99 |
| `rev84_only` | 35 | +5.1% | +3.5% | 89% | 5.89 | +4.2% | +3.0% | +1.1% | 1.06 |
| `rev63_only` | 35 | +4.9% | +3.4% | 77% | 3.90 | +3.4% | +5.0% | +1.1% | 1.08 |
| `rev63_dd84` | 35 | +4.8% | +3.3% | 80% | 4.72 | +3.2% | +4.7% | +1.5% | 1.12 |
| `dd84_only` | 35 | +4.8% | +3.2% | 74% | 4.83 | +3.1% | +4.5% | +2.0% | 1.19 |
| `base` | 35 | +4.7% | +3.2% | 77% | 5.10 | +3.5% | +3.8% | +1.0% | 1.11 |
| `rev84_dd84` | 35 | +4.7% | +3.2% | 77% | 5.10 | +3.5% | +3.8% | +1.0% | 1.11 |
| `top10` | 35 | +4.7% | +3.2% | 77% | 5.10 | +3.5% | +3.8% | +1.0% | 1.11 |
| `cap3` | 35 | +4.7% | +3.2% | 77% | 5.18 | +3.5% | +3.0% | +1.6% | 1.10 |
| `cap2` | 35 | +4.6% | +3.0% | 80% | 5.68 | +3.2% | +3.5% | +1.5% | 1.08 |
| `top15` | 35 | +4.4% | +2.9% | 77% | 6.30 | +3.1% | +3.5% | +1.1% | 1.09 |
| `ivol` | 35 | +4.4% | +2.8% | 77% | 3.73 | +3.5% | +3.1% | -0.6% | 1.04 |
| `dd63_only` | 35 | +4.2% | +2.6% | 71% | 3.41 | +2.3% | +4.8% | +1.0% | 1.23 |
| `dd126_only` | 35 | +4.2% | +2.6% | 69% | 4.17 | +2.3% | +4.4% | +1.6% | 1.21 |
| `top20` | 35 | +4.1% | +2.5% | 83% | 5.93 | +2.7% | +3.2% | +0.6% | 1.06 |
| `rev126_only` | 35 | +4.0% | +2.4% | 71% | 4.79 | +2.4% | +2.8% | +1.9% | 1.18 |
| `rev126_dd84` | 35 | +4.0% | +2.4% | 69% | 4.29 | +2.4% | +3.2% | +1.1% | 1.19 |
| `low_beta` | 35 | +3.7% | +2.1% | 86% | 3.99 | +2.6% | +2.1% | -0.1% | 0.85 |
| `rev42_only` | 35 | +3.7% | +2.1% | 77% | 3.68 | +2.1% | +3.4% | +0.1% | 1.02 |
| `rev42_dd84` | 35 | +3.7% | +2.1% | 74% | 3.96 | +2.1% | +3.2% | +0.5% | 1.08 |
| `cap1` | 35 | +3.6% | +2.1% | 71% | 5.23 | +2.1% | +2.4% | +1.3% | 1.04 |
| `dd42_only` | 35 | +3.6% | +2.0% | 71% | 3.58 | +2.0% | +2.7% | +1.3% | 1.22 |
| `dd21_only` | 35 | +3.4% | +1.9% | 60% | 1.69 | +1.6% | +3.9% | +0.3% | 1.27 |
| `rev21_only` | 35 | +3.1% | +1.6% | 66% | 1.50 | +1.0% | +4.4% | +0.2% | 1.08 |
| `rev21_dd84` | 35 | +3.0% | +1.4% | 63% | 2.10 | +0.8% | +4.2% | +0.3% | 1.15 |

## Read

The production `base` earns +3.18% over SPY per 21 sessions (episode t 5.10). The best raw variant is `no_above20` at +4.05% (episode t 4.99), but the holdout and the beta column are the tests that matter. A variant that wins only by raising beta is not a new event signal. The baseline is hard to beat on a risk-adjusted basis; treat any winner as a forward-test candidate, not a replacement.

## Caveats

- Only 35 primary events and six independent episodes; the holdout has five events.
- This is an event study, not a portfolio; overlapping episodes are clustered.
- The baseline is the production rebound sleeve. Any variant that wins only in development/validation and not in the holdout is not a promotion.
