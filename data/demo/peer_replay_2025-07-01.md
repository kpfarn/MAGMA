# Peer-momentum replay from October

Protocol `peer-replay-v1` · generated 2026-11-27T15:52:54.499032+00:00 · data through 2026-11-24.

**This is a walk-forward replay, not a clean prospective forward test.** The signal definition was chosen using data through 2026-10-02, and the October start was chosen after seeing the October–November outcomes. It is a sanity check only.

Start: **2025-07-01** · grid dates: 71 · settled: 67 · pending: 4.

## Settled 21-session baskets

| Sleeve | n | Mean net % | Hit | Min % | Max % |
|---|---:|---:|---:|---:|---:|
| `candidate` | 67 | +2.943 | 0.69 | -9.48 | +20.65 |
| `existing` | 67 | +0.463 | 0.10 | -0.74 | +8.86 |
| `coskew` | 67 | +2.259 | 0.70 | -16.67 | +16.36 |
| `random` | 67 | +1.620 | 0.60 | -7.45 | +13.56 |
| `shuffled` | 67 | +1.173 | 0.63 | -11.44 | +9.19 |
| `ownmom` | 67 | +2.844 | 0.66 | -27.71 | +41.78 |
| `peer_at_gsb` | 67 | +0.405 | 0.10 | -2.05 | +10.22 |

Candidate minus existing: **+2.480%** across 67 settled observations (39 positive).

Mean candidate IC: -0.0056.

## Snapshots

| As-of | Status | State | Candidate net % | Existing net % | Coskew net % |
|---|---|---|---:|---:|---:|
| 2025-07-02 | settled | gap_peer | -4.40 | +0.00 | -1.71 |
| 2025-07-10 | settled | gap_peer | -4.97 | +0.00 | -0.92 |
| 2025-07-17 | settled | gap_peer | +1.35 | +0.00 | -1.43 |
| 2025-07-24 | settled | gap_peer | +3.14 | +0.00 | -0.36 |
| 2025-07-31 | settled | gap_peer | -1.15 | +0.00 | +0.23 |
| 2025-08-07 | settled | gsb_rebound | +2.52 | +2.52 | +2.52 |
| 2025-08-14 | settled | gsb_rebound | +3.85 | +3.85 | +3.85 |
| 2025-08-21 | settled | gsb_rebound | +3.15 | +3.15 | +3.15 |
| 2025-08-28 | settled | gsb_rebound | +3.99 | +3.99 | +3.99 |
| 2025-09-05 | settled | gsb_rebound | +8.86 | +8.86 | +8.86 |
| 2025-09-12 | settled | gsb_rebound | +7.02 | +7.02 | +7.02 |
| 2025-09-19 | settled | gsb_rebound | +2.38 | +2.38 | +2.38 |
| 2025-09-26 | settled | gsb_rebound | -0.75 | -0.75 | -0.75 |
| 2025-10-03 | settled | gap_peer | +1.75 | +0.00 | -2.43 |
| 2025-10-10 | settled | gap_peer | +4.93 | +0.00 | +2.48 |
| 2025-10-17 | settled | gap_peer | -2.19 | +0.00 | +3.43 |
| 2025-10-24 | settled | gap_peer | -2.40 | +0.00 | +4.34 |
| 2025-10-31 | settled | gap_peer | +2.54 | +0.00 | +6.33 |
| 2025-11-07 | settled | gap_peer | +3.04 | +0.00 | +1.19 |
| 2025-11-14 | settled | gap_peer | +10.27 | +0.00 | -1.86 |
| 2025-11-21 | settled | gap_peer | +6.91 | +0.00 | +0.22 |
| 2025-12-01 | settled | gap_peer | +4.59 | +0.00 | -1.03 |
| 2025-12-08 | settled | gap_peer | +5.61 | +0.00 | +0.22 |
| 2025-12-15 | settled | gap_peer | +5.06 | +0.00 | -1.59 |
| 2025-12-22 | settled | gap_peer | +12.33 | +0.00 | +1.26 |
| 2025-12-30 | settled | gap_peer | +4.10 | +0.00 | +2.40 |
| 2026-01-07 | settled | gap_peer | -0.26 | +0.00 | +13.15 |
| 2026-01-14 | settled | gap_peer | +4.84 | +0.00 | +14.29 |
| 2026-01-22 | settled | gap_peer | +4.11 | +0.00 | +10.47 |
| 2026-01-29 | settled | gap_peer | -2.10 | +0.00 | +8.35 |
| 2026-02-05 | settled | gap_peer | -4.22 | +0.00 | +2.66 |
| 2026-02-12 | settled | gap_peer | -3.49 | +0.00 | +1.46 |
| 2026-02-20 | settled | gap_peer | -9.48 | +0.00 | -1.03 |
| 2026-02-27 | settled | gap_peer | -5.56 | +0.00 | -6.08 |
| 2026-03-06 | settled | gap_peer | +3.44 | +0.00 | +0.54 |
| 2026-03-13 | settled | gap_peer | +7.38 | +0.00 | +1.93 |
| 2026-03-20 | settled | gap_peer | +10.00 | +0.00 | +0.51 |
| 2026-03-27 | settled | gap_peer | +16.90 | +0.00 | +3.68 |
| 2026-04-06 | settled | gap_peer | +20.65 | +0.00 | +6.07 |
| 2026-04-13 | settled | gap_peer | +14.44 | +0.00 | +3.30 |
| 2026-04-20 | settled | gap_peer | +10.34 | +0.00 | -0.94 |
| 2026-04-27 | settled | gap_peer | +15.12 | +0.00 | +3.75 |
| 2026-05-04 | settled | gap_peer | +10.74 | +0.00 | +2.09 |
| 2026-05-11 | settled | gap_peer | +4.56 | +0.00 | -2.89 |
| 2026-05-18 | settled | gap_peer | +2.83 | +0.00 | +0.07 |
| 2026-05-26 | settled | gap_peer | -2.07 | +0.00 | -4.15 |
| 2026-06-02 | settled | gap_peer | +3.06 | +0.00 | -8.44 |
| 2026-06-09 | settled | gap_peer | -0.93 | +0.00 | +0.80 |
| 2026-06-16 | settled | gap_peer | +2.57 | +0.00 | +0.36 |
| 2026-06-24 | settled | gap_peer | +3.89 | +0.00 | +4.63 |
| 2026-07-01 | settled | gap_peer | +0.32 | +0.00 | +10.31 |
| 2026-07-09 | settled | gap_peer | -0.30 | +0.00 | +6.23 |
| 2026-07-16 | settled | gap_peer | +2.88 | +0.00 | +16.36 |
| 2026-07-23 | settled | gap_peer | +7.96 | +0.00 | +10.63 |
| 2026-07-30 | settled | gap_peer | +6.11 | +0.00 | +10.37 |
| 2026-08-06 | settled | gap_peer | +5.28 | +0.00 | +3.87 |
| 2026-08-13 | settled | gap_peer | -3.51 | +0.00 | +0.77 |
| 2026-08-20 | settled | gap_peer | +1.61 | +0.00 | -0.41 |
| 2026-08-27 | settled | gap_peer | -6.30 | +0.00 | -0.02 |
| 2026-09-03 | settled | gap_peer | -4.97 | +0.00 | +2.32 |
| 2026-09-11 | settled | gap_peer | -0.80 | +0.00 | +0.52 |
| 2026-09-18 | settled | gap_peer | +2.69 | +0.00 | +7.13 |
| 2026-09-25 | settled | gap_peer | +1.03 | +0.00 | +13.16 |
| 2026-10-02 | settled | gap_peer | -2.03 | +0.00 | +5.85 |
| 2026-10-09 | settled | gap_peer | +1.58 | +0.00 | -6.04 |
| 2026-10-16 | settled | gap_peer | +1.45 | +0.00 | -9.43 |
| 2026-10-23 | settled | gap_peer | -4.08 | +0.00 | -16.67 |
| 2026-10-30 | pending | gap_peer | – | +0.00 | – |
| 2026-11-06 | pending | gap_peer | – | +0.00 | – |
| 2026-11-13 | pending | gap_peer | – | +0.00 | – |
| 2026-11-20 | pending | gap_peer | – | +0.00 | – |

## Read

With only a handful of settled observations, this is a direction check, not evidence. A positive replay does not validate the signal; a negative replay does not kill it. The clean test remains the prospective ledger.
