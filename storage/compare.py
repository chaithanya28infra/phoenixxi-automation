"""
Diff two saved eligibility reports (e.g. week-over-week).
"""

from __future__ import annotations

import pandas as pd


def compare_eligibility_snapshots(
    report_a: list[dict],
    label_a: str,
    report_b: list[dict],
    label_b: str,
) -> pd.DataFrame:
    """
    Outer-join on Player. Expects rows with Player, Matches Played, Games, Eligible.
    """
    if not report_a and not report_b:
        return pd.DataFrame()

    def prep(records: list[dict], tag: str) -> pd.DataFrame:
        if not records:
            return pd.DataFrame(columns=["Player"]).set_index("Player")
        df = pd.DataFrame(records)
        return df.rename(
            columns={
                "Matches Played": f"Matches ({tag})",
                "Games": f"Games ({tag})",
                "Eligible": f"Eligible ({tag})",
            }
        ).set_index("Player")

    da = prep(report_a, label_a)
    db = prep(report_b, label_b)
    out = da.join(db, how="outer")
    ma = f"Matches ({label_a})"
    mb = f"Matches ({label_b})"
    if ma in out.columns and mb in out.columns:
        out["Δ matches"] = out[mb].fillna(0) - out[ma].fillna(0)
    return out.reset_index().sort_values(by="Player", key=lambda s: s.str.lower())
