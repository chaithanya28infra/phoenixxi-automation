import hashlib
from pathlib import Path

from bs4 import BeautifulSoup

from scraper.browser import create_driver
from scraper.fixtures import match_id_from_url
from scraper.page_load import load_url
from scraper.scorecard_parse import extract_team_batting_and_dnb_text
from core.normalize import extract_matching_players_from_text

DEFAULT_SCORECARD_CACHE = Path("data/scorecard_cache")


def _cache_path_for_url(scorecard_url: str, cache_dir: Path) -> Path:
    mid = match_id_from_url(scorecard_url)
    if mid:
        return cache_dir / f"{mid}.html"
    h = hashlib.sha256(scorecard_url.encode()).hexdigest()[:16]
    return cache_dir / f"url_{h}.html"


def _parse_team_players(html: str, team_name: str, matcher: dict) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    team_block = extract_team_batting_and_dnb_text(soup, team_name)
    if not team_block.strip():
        return []
    return sorted(extract_matching_players_from_text(team_block, matcher))


def fetch_scorecard_players(
    scorecard_url: str,
    team_name: str,
    matcher: dict,
    headless: bool = True,
    wait_seconds: int = 6,
    game_number: int | None = None,
    max_retries: int = 3,
    use_cache: bool = False,
    cache_dir: Path | None = None,
    save_html_dump: bool = False,
):
    """
    Resolve tracked players for one scorecard. Optional HTML cache keyed by matchId.
    When use_cache is True and a cached file exists, the browser is skipped for that match.
    """
    cdir = cache_dir if cache_dir is not None else DEFAULT_SCORECARD_CACHE
    cache_path = _cache_path_for_url(scorecard_url, cdir)

    if use_cache and cache_path.exists():
        html = cache_path.read_text(encoding="utf-8")
        return _parse_team_players(html, team_name, matcher)

    driver = create_driver(headless=headless)
    try:
        load_url(
            driver,
            scorecard_url,
            wait_seconds=wait_seconds,
            max_retries=max_retries,
        )
        html = driver.page_source
        if save_html_dump and game_number is not None:
            Path("outputs").mkdir(exist_ok=True)
            Path(f"outputs/game_{game_number}.html").write_text(html, encoding="utf-8")
        if use_cache:
            cdir.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(html, encoding="utf-8")

        return _parse_team_players(html, team_name, matcher)
    finally:
        driver.quit()
