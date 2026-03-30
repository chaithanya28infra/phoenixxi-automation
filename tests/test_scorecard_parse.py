"""Parser tests using saved CricClubs HTML (no browser)."""

from pathlib import Path
import re

import pytest
from bs4 import BeautifulSoup

from scraper.scorecard_parse import extract_team_batting_and_dnb_text

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "outputs" / "game_1.html"

def _guess_two_team_names(soup: BeautifulSoup) -> tuple[str, str] | None:
    """
    Try to infer the two team names from the scorecard HTML.
    Works across saved games that may change over time.
    """
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    # Examples: "League: Phoenix XI vs Huskies - Cricket Phoenix"
    m = re.search(r":\s*(.+?)\s+vs\s+(.+?)\s+-", title, flags=re.I)
    if m:
        return (m.group(1).strip(), m.group(2).strip())

    kw = soup.find("meta", attrs={"name": "keywords"})
    if kw and kw.get("content"):
        parts = [p.strip() for p in kw["content"].split(",") if p.strip()]
        # Often: "... , TeamA, TeamB, ..."
        if len(parts) >= 2:
            return (parts[-2], parts[-1])
    return None


@pytest.mark.skipif(not SAMPLE.is_file(), reason="outputs/game_1.html not present")
def test_phoenix_batting_and_dnb_count():
    soup = BeautifulSoup(SAMPLE.read_text(encoding="utf-8"), "html.parser")
    teams = _guess_two_team_names(soup)
    if teams is None:
        pytest.skip("Could not infer team names from saved scorecard HTML")
    a, b = teams
    ta = extract_team_batting_and_dnb_text(soup, a)
    tb = extract_team_batting_and_dnb_text(soup, b)
    assert len([ln for ln in ta.splitlines() if ln.strip()]) > 0
    assert len([ln for ln in tb.splitlines() if ln.strip()]) > 0


@pytest.mark.skipif(not SAMPLE.is_file(), reason="outputs/game_1.html not present")
def test_opponent_innings_is_separate():
    soup = BeautifulSoup(SAMPLE.read_text(encoding="utf-8"), "html.parser")
    teams = _guess_two_team_names(soup)
    if teams is None:
        pytest.skip("Could not infer team names from saved scorecard HTML")
    a, b = teams
    ta = extract_team_batting_and_dnb_text(soup, a)
    tb = extract_team_batting_and_dnb_text(soup, b)
    # At least one name differs between the two innings blocks
    set_a = {ln.strip() for ln in ta.splitlines() if ln.strip()}
    set_b = {ln.strip() for ln in tb.splitlines() if ln.strip()}
    assert set_a
    assert set_b
    assert set_a != set_b
