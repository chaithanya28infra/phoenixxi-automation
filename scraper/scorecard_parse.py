"""
Parse CricClubs full scorecard HTML: team batting table + Did not bat only.

Anchors on the innings header whose text includes the team name and \"innings\",
so opponent batting and bowling figures are excluded.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from bs4 import BeautifulSoup

from core.normalize import normalize_text

if TYPE_CHECKING:
    from bs4.element import Tag


def _batting_table_for_team(soup: BeautifulSoup, team_name: str) -> Tag | None:
    team_norm = normalize_text(team_name)
    for th in soup.find_all("th"):
        line = normalize_text(th.get_text(" ", strip=True))
        if team_norm not in line or "innings" not in line:
            continue
        table = th.find_parent("table")
        if table is None:
            continue
        thead = table.find("thead")
        if thead is None:
            continue
        head_plain = thead.get_text(" ", strip=True)
        # Batting vs bowling: batting has 4s/6s/SR; bowling has Overs/Econ/Wicket columns.
        if "4s" not in head_plain and "6s" not in head_plain:
            continue
        if "econ" in head_plain.lower():
            continue
        return table
    return None


def _primary_batsman_name_from_row_th(th: Tag) -> str | None:
    """First viewPlayer link with a <b> name in the batsman cell."""
    for a in th.find_all("a", href=True):
        href = a.get("href", "")
        if "viewPlayer.do" not in href and "ViewPlayer.do" not in href:
            continue
        b = a.find("b")
        if b:
            name = b.get_text(strip=True)
            if name:
                return re.sub(r"\*+$", "", name).strip()
    return None


def _names_from_batting_table(table: Tag) -> list[str]:
    names: list[str] = []
    tbody = table.find("tbody")
    if tbody is None:
        return names
    for tr in tbody.find_all("tr"):
        th = tr.find("th")
        if th is None:
            continue
        label = th.get_text(" ", strip=True)
        low = label.lower()
        if low.startswith("extras") or low.startswith("total"):
            continue
        nm = _primary_batsman_name_from_row_th(th)
        if nm:
            names.append(nm)
    return names


def _names_from_dnb_after_batting(batting_table: Tag) -> list[str]:
    names: list[str] = []
    node = batting_table.find_next_sibling()
    while node is not None:
        if getattr(node, "name", None) == "table":
            text = node.get_text(" ", strip=True).lower()
            if "did not bat" in text:
                for a in node.find_all("a", href=True):
                    href = a.get("href", "")
                    if "viewPlayer.do" not in href and "ViewPlayer.do" not in href:
                        continue
                    b = a.find("b")
                    if b:
                        n = b.get_text(strip=True)
                        if n:
                            names.append(n)
                break
        node = node.find_next_sibling()
    return names


def extract_team_batting_and_dnb_text(soup: BeautifulSoup, team_name: str) -> str:
    """
    Flattened text from the team's batting innings + DNB blocks only.
    Used for substring matching against the matcher.
    """
    table = _batting_table_for_team(soup, team_name)
    if table is None:
        return ""
    parts: list[str] = []
    parts.extend(_names_from_batting_table(table))
    parts.extend(_names_from_dnb_after_batting(table))
    return "\n".join(parts)
