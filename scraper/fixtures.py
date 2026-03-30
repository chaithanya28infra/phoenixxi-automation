import time
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

from scraper.browser import create_driver
from scraper.page_load import load_url

# Match completed-game scorecard links; exclude nav links to league batting records etc.
_SCORECARD_PATH_FRAGMENTS = (
    "scorecard.do",
    "fullscorecard.do",
    "viewscorecard.do",
)


def match_id_from_url(url: str) -> str | None:
    try:
        q = parse_qs(urlparse(url).query)
    except Exception:
        return None
    raw = (q.get("matchId") or q.get("matchid") or [None])[0]
    if raw is None:
        return None
    if not str(raw).isdigit():
        return None
    return str(raw)


def _is_scorecard_href(href: str, fixtures_url: str) -> bool:
    if not href or href.strip().startswith("#"):
        return False
    low = href.lower()
    if "javascript:" in low:
        return False
    if not any(frag in low for frag in _SCORECARD_PATH_FRAGMENTS):
        return False
    full = urljoin(fixtures_url, href)
    return match_id_from_url(full) is not None


def extract_scorecard_links(
    fixtures_url: str,
    headless: bool = True,
    wait_seconds: int = 6,
    max_retries: int = 3,
):
    """
    Collect unique scorecard URLs for real fixtures, sorted by matchId.

    Filters out duplicate matchIds, invalid URLs, and non-scorecard links.
    """
    driver = create_driver(headless=headless)
    try:
        load_url(driver, fixtures_url, wait_seconds=wait_seconds, max_retries=max_retries)
        soup = BeautifulSoup(driver.page_source, "html.parser")

        by_match: dict[str, str] = {}
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if not _is_scorecard_href(href, fixtures_url):
                continue
            full = urljoin(fixtures_url, href)
            mid = match_id_from_url(full)
            if mid is None:
                continue
            # Prefer canonical-looking fullScorecard URLs when duplicates differ only by path.
            existing = by_match.get(mid)
            if existing is None or ("fullscorecard" in full.lower() and "fullscorecard" not in existing.lower()):
                by_match[mid] = full

        # Stable order: numeric match id
        def sort_key(item: tuple[str, str]) -> tuple[int, str]:
            mid, url = item
            return (int(mid), url)

        ordered = sorted(by_match.items(), key=sort_key)
        return [url for _, url in ordered]
    finally:
        driver.quit()
