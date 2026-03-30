"""
Template summaries over the eligibility table (LLM hook can replace this later).
"""

from __future__ import annotations

import pandas as pd


def summarize_eligibility(df: pd.DataFrame, team_name: str = "", min_games: int | None = None) -> str:
    """Short markdown-friendly summary for Streamlit."""
    if df.empty:
        suffix = f" for **{team_name}**" if team_name else ""
        return f"No roster rows to summarize{suffix}. Paste or load a player list, then run the report."

    eligible = df[df["Eligible"] == "Yes"]
    pending = df[df["Eligible"] == "No"]
    top = eligible.nlargest(5, "Matches Played") if not eligible.empty else pd.DataFrame()

    lines: list[str] = []
    head = f"**{team_name}**" if team_name else "**Team**"
    lines.append(f"{head} — {len(eligible)} eligible, {len(pending)} below threshold, {len(df)} on roster.")
    if min_games is not None:
        lines.append(f"Threshold: **{min_games}** matches.")
    if not top.empty:
        lines.append("")
        lines.append("Most appearances (eligible):")
        for _, row in top.iterrows():
            n = int(float(row["Matches Played"]))
            lines.append(f"- {row['Player']}: **{n}**")
    if not pending.empty:
        close = pending.nlargest(5, "Matches Played")
        lines.append("")
        lines.append("Closest to threshold (not yet eligible):")
        for _, row in close.iterrows():
            n = int(float(row["Matches Played"]))
            lines.append(f"- {row['Player']}: {n}")
    return "\n".join(lines)
