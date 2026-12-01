# Peer-momentum replay from October

Protocol `peer-replay-v1` · generated 2026-11-25T23:26:57.280431+00:00 · data through 2026-11-24.

**This is a walk-forward replay, not a clean prospective forward test.** The signal definition was chosen using data through 2026-10-02, and the October start was chosen after seeing the October–November outcomes. It is a sanity check only.

Start: **2026-10-09** · grid dates: 7 · settled: 3 · pending: 4.

## Settled 21-session baskets

| Sleeve | n | Mean net % | Hit | Min % | Max % |
|---|---:|---:|---:|---:|---:|
| `candidate` | 3 | -0.350 | 0.67 | -4.08 | +1.58 |
| `existing` | 3 | +0.000 | 0.00 | +0.00 | +0.00 |
| `coskew` | 3 | -10.714 | 0.00 | -16.67 | -6.04 |
| `random` | 3 | -1.047 | 0.00 | -2.83 | -0.13 |
| `shuffled` | 3 | -2.901 | 0.33 | -5.26 | +0.67 |
| `ownmom` | 3 | -9.209 | 0.33 | -20.37 | +3.42 |
| `peer_at_gsb` | 3 | +0.000 | 0.00 | +0.00 | +0.00 |

Candidate minus existing: **-0.350%** across 3 settled observations (2 positive).

Mean candidate IC: 0.134.

## Snapshots

| As-of | Status | State | Candidate net % | Existing net % | Coskew net % |
|---|---|---|---:|---:|---:|
| 2026-10-09 | settled | gap_peer | +1.58 | +0.00 | -6.04 |
| 2026-10-16 | settled | gap_peer | +1.45 | +0.00 | -9.43 |
| 2026-10-23 | settled | gap_peer | -4.08 | +0.00 | -16.67 |
| 2026-10-30 | pending | gap_peer | – | +0.00 | – |
| 2026-11-06 | pending | gap_peer | – | +0.00 | – |
| 2026-11-13 | pending | gap_peer | – | +0.00 | – |
| 2026-11-20 | pending | gap_peer | – | +0.00 | – |

## Read

With only a handful of settled observations, this is a direction check, not evidence. A positive replay does not validate the signal; a negative replay does not kill it. The clean test remains the prospective ledger.
