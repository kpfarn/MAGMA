"""Rebuild the top-100 cohort grid for cohort sensitivity.

This mirrors ``peer_tertiary.build_inputs`` but selects the top 100 names by
dollar volume instead of the production top 200.  It writes
``data/demo/peer_100_inputs.csv`` and does not touch the production grid.

Run from backend/::

    ../venv/bin/python peer_100.py
"""

from __future__ import annotations

import os

import pandas as pd

try:
    import peer_tertiary as pt
except ImportError:
    from . import peer_tertiary as pt

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
OUT = os.path.join(DEMO, "peer_100_inputs.csv")


def main() -> None:
    pt.OUT_CSV = OUT
    pt.bs.PRIMARY_UNIVERSE = 100
    frame = pt.build_inputs()
    final = []
    for row in frame.itertuples(index=False):
        if row.state == "gsb":
            final.append(row.peer_current_net)
        elif (row.calm and pd.notna(row.dispersion_pct)
              and row.dispersion_pct < 0.5 and pd.notna(row.momentum_net)):
            final.append(
                row.momentum_risk_long_cap_net
                if pd.notna(row.momentum_risk_long_cap_net)
                else row.peer_current_net
            )
        else:
            final.append(row.peer_current_net)
    frame["tertiary_final_current_net"] = final
    frame.to_csv(OUT, index=False)
    print(f"wrote {OUT} ({len(frame)} rows)")


if __name__ == "__main__":
    main()
