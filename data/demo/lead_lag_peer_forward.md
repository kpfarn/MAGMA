# GSB-2 rebound + peer-momentum gap-filler forward ledger

Protocol `gsb-peer-forward-v1` · created 2026-11-25T22:52:41+00:00 · checked 2026-12-03.

**Rule:** hold the 84-session rebound top-10 inside a 21-session post-GSB-2 window; otherwise hold the downside peer momentum top-10. Entries are at the next session's close and settle after 21 sessions. This is the clean prospective test; the historical comparison is in `peer_vs_existing.md`.

**Seed snapshot:** the latest close predated ledger creation, so the first row is explicitly flagged `seed`. It is included for monitoring but should be reported separately from a fully real-time entry.

## Current state

- Checked through **2026-12-03**.
- Holdings as of **2026-12-02** — no new weekly snapshot; showing the last recorded holdings.
- State: **gap_peer** · source: `peer_momentum_21`.
- Last GSB-2 signal: 2025-09-03.
- Picks: DUK, DIS, APP, COHR, TER, CIEN, NEE, UPS, LRCX, AMAT.
- Snapshot status: pending_settlement.

## Ledger

| As-of | State | Source | Status | Entry | Settle | Basket % | EW % | Net excess EW % | Hit |
|---|---|---|---|---|---|---:|---:|---:|---:|
| 2026-11-24 | gap_peer | `peer_momentum_21` | pending_settlement | 2026-11-25 | — | — | — | — | — |
| 2026-12-02 | gap_peer | `peer_momentum_21` | pending_settlement | 2026-12-03 | — | — | — | — | — |

No snapshot has settled yet. The first entry will be the next session's close once the panel advances, and will settle 21 sessions later. Refresh with `make prices && make panel` before the next `make peer-forward` to fill the entry date.

## Pending

2 snapshot(s) pending entry or settlement.

The ledger is append-only for snapshots. It updates entry dates and settlement returns in place; it never inserts a snapshot dated before `created_at`.
