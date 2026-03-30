import pandas as pd


def apply_eligibility(df: pd.DataFrame, min_games: int) -> pd.DataFrame:
    if df.empty:
        return df
    out = df.copy()
    out["Eligible"] = out["Matches Played"].apply(lambda n: "Yes" if n >= min_games else "No")
    return out