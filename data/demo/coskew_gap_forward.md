# GSB-2 rebound + coskew gap-filler forward ledger

Protocol `gsb-coskew-forward-v1` · created 2026-11-25T22:53:13+00:00 · checked 2026-11-24.

**Rule:** hold the 84-session rebound top-10 inside a 21-session post-GSB-2 window; otherwise hold the low-coskew top-10. Entries are at the next session's close and settle after 21 sessions. This is the clean prospective test; the historical comparison is in `coskew_vs_existing.md`.

**Seed snapshot:** the latest close predated ledger creation, so the first row is explicitly flagged `seed`. It is included for monitoring but should be reported separately from a fully real-time entry.

## Current state

- Checked through **2026-11-24**.
- Holdings as of **2026-11-24** — seed snapshot: latest close before ledger creation; entry is the next session close.
- State: **gap_coskew** · source: `coskew10`.
- Last GSB-2 signal: 2025-09-03.
- Picks: CRWD, PSX, MPC, WMB, AVGO, XOM, SLB, AMD, CVX, DVN.
- Snapshot status: pending_entry.

## Ledger

| As-of | State | Source | Status | Entry | Settle | Basket % | EW % | Net excess EW % | Hit |
|---|---|---|---|---|---|---:|---:|---:|---:|
| 2026-11-24 | gap_coskew | `coskew10` | pending_entry | — | — | — | — | — | — |

No snapshot has settled yet. The first entry will be the next session's close once the panel advances, and will settle 21 sessions later. Refresh with `make prices && make panel` before the next `make coskew-forward` to fill the entry date.

## Pending

1 snapshot(s) pending entry or settlement.

The ledger is append-only for snapshots. It updates entry dates and settlement returns in place; it never inserts a snapshot dated before `created_at`.
