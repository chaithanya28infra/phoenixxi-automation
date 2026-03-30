import re


def normalize_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"\(c\)|\(wk\)|\(c/wk\)|†|\*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def build_player_matcher(player_list: list[str], aliases_data: dict) -> dict:
    matcher = {}
    for player in player_list:
        aliases = aliases_data.get(player, [player])
        normalized_aliases = sorted({normalize_text(a) for a in aliases if a.strip()})
        matcher[player] = normalized_aliases
    return matcher


def extract_matching_players_from_text(text: str, matcher: dict) -> list[str]:
    normalized_page = normalize_text(text)
    found = []
    for canonical_name, aliases in matcher.items():
        if any(alias and alias in normalized_page for alias in aliases):
            found.append(canonical_name)
    return found