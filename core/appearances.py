import pandas as pd


def build_appearance_report(per_game_players: list[dict], player_list: list[str]) -> pd.DataFrame:
    player_games = {player: [] for player in player_list}

    for game in per_game_players:
        game_num = game["game"]
        for player in game["players"]:
            if player in player_games:
                player_games[player].append(game_num)

    rows = []
    for player, games in player_games.items():
        rows.append(
            {
                "Player": player,
                "Matches Played": len(games),
                "Games": ", ".join(map(str, games)) if games else "",
            }
        )

    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values(by=["Matches Played", "Player"], ascending=[False, True]).reset_index(drop=True)
    return df