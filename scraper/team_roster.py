"""
Extract player names from a CricClubs team roster page (viewTeam.do).

Uses the same browser session as other scrapers so Cloudflare / JS-rendered pages work.
"""

from __future__ import annotations

import logging
import re
import time
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from scraper.browser import create_driver
from scraper.page_load import load_url

logger = logging.getLogger(__name__)


def is_team_roster_url(url: str) -> bool:
    p = urlparse(url.strip())
    return "viewteam.do" in p.path.lower()


_JUNK_VISIBLE = frozenset(
    {
        "",
        "view profile",
        "profile",
        "view",
        "more",
        "click here",
        "watch ball video",
        "watch player highlight video",
    }
)


def _clean_player_label(raw: str) -> str:
    return re.sub(r"\*+$", "", (raw or "").strip()).strip()


def _is_usable_name(s: str) -> bool:
    t = _clean_player_label(s)
    if len(t) < 2:
        return False
    return t.lower() not in _JUNK_VISIBLE


def _name_from_open_video_js_for_pid(text: str, player_id: str) -> str | None:
    """Match the display name for this playerId inside openVideoHTMLvs(id, kind, 'Name')."""
    m = re.search(
        rf"openVideoHTMLvs\s*\(\s*['\"]?{re.escape(player_id)}['\"]?\s*,\s*['\"][^'\"]*['\"]\s*,\s*['\"]([^'\"]+)['\"]",
        text,
        re.I,
    )
    if m:
        return _clean_player_label(m.group(1))
    return None


def _pid_to_name_from_roster_datatable(soup: BeautifulSoup) -> dict[str, str]:
    """
    viewTeam.do often includes a DataTables grid: col0 = numeric playerId, col1 = name.
    """
    out: dict[str, str] = {}
    for tr in soup.find_all("tr", attrs={"role": "row"}):
        tds = tr.find_all("td", recursive=False)
        if len(tds) < 2:
            continue
        pid = tds[0].get_text(strip=True)
        raw = tds[1].get_text(strip=True)
        if not pid.isdigit():
            continue
        low = raw.lower()
        if low in ("name", "player", "player name"):
            continue
        if not _is_usable_name(raw):
            continue
        out[pid] = _clean_player_label(raw)
    return out


def _name_from_team_player_card(a) -> str | None:
    """
    Card layout: name is in h3/h4 inside div.team-player-text above the View Profile button.
    """
    parent = a.find_parent("div", class_=lambda c: c and "team-player-text" in c)
    if not parent:
        return None
    for tag in ("h3", "h4"):
        h = parent.find(tag)
        if not h:
            continue
        t = _clean_player_label(h.get_text(" ", strip=True))
        t = re.sub(r"\s+Verified\s*$", "", t, flags=re.I).strip()
        if _is_usable_name(t):
            return t
    return None


def _ancestor_html_blob(a, max_depth: int = 8) -> str:
    parts: list[str] = []
    n = a
    for _ in range(max_depth):
        if n is None:
            break
        parts.append(str(n))
        n = n.parent
    return "\n".join(parts)


def _resolve_name_from_player_anchor(
    a,
    player_id: str,
    full_page_html: str,
    table_map: dict[str, str],
) -> str | None:
    """Team pages: table map, card h4, or scorecard-style <b> / openVideo JS."""
    if player_id in table_map:
        return table_map[player_id]

    b = a.find("b")
    if b:
        t = _clean_player_label(b.get_text(" ", strip=True))
        if _is_usable_name(t):
            return t

    direct = _clean_player_label(a.get_text(" ", strip=True))
    if _is_usable_name(direct):
        return direct

    title = _clean_player_label((a.get("title") or "").strip())
    if _is_usable_name(title):
        return title

    img = a.find("img")
    if img and img.get("alt"):
        alt = _clean_player_label(img["alt"])
        if _is_usable_name(alt):
            return alt

    # Sibling/hidden anchors often include openVideoHTMLvs('pid','bt','Full Name')
    blob = _ancestor_html_blob(a)
    js_name = _name_from_open_video_js_for_pid(blob, player_id)
    if js_name and _is_usable_name(js_name):
        return js_name

    tr = a.find_parent("tr")
    if tr:
        js_name = _name_from_open_video_js_for_pid(str(tr), player_id)
        if js_name and _is_usable_name(js_name):
            return js_name
        for tag in tr.find_all(["b", "strong"]):
            t = _clean_player_label(tag.get_text(" ", strip=True))
            if _is_usable_name(t):
                return t

    card_name = _name_from_team_player_card(a)
    if card_name:
        return card_name

    node = a.parent
    for _ in range(6):
        if node is None:
            break
        for tag in node.find_all(["b", "strong"]):
            if tag in a.descendants:
                continue
            t = _clean_player_label(tag.get_text(" ", strip=True))
            if _is_usable_name(t):
                return t
        node = node.parent

    # Name often appears in openVideoHTMLvs anywhere on the page, not near the anchor.
    js_name = _name_from_open_video_js_for_pid(full_page_html, player_id)
    if js_name and _is_usable_name(js_name):
        return js_name

    return None


def extract_player_names_from_team_html(html: str, page_url: str) -> list[str]:
    """
    Collect unique player names from viewPlayer.do links, in first-seen order.

    Deduplicates by playerId from the query string so nav/footer duplicates collapse.
    """
    soup = BeautifulSoup(html, "html.parser")
    base = page_url.strip()
    table_map = _pid_to_name_from_roster_datatable(soup)
    order: list[str] = []
    seen_ids: set[str] = set()

    for a in soup.find_all("a", href=True):
        href = a.get("href") or ""
        if "viewplayer.do" not in href.lower():
            continue
        full = urljoin(base, href)
        try:
            q = parse_qs(urlparse(full).query)
        except Exception:
            continue
        pid = (q.get("playerId") or q.get("playerid") or [None])[0]
        if pid is None or not str(pid).isdigit():
            continue
        if pid in seen_ids:
            continue

        raw = _resolve_name_from_player_anchor(a, pid, html, table_map)
        if raw is None or not _is_usable_name(raw):
            continue

        seen_ids.add(pid)
        order.append(_clean_player_label(raw))

    # If every anchor failed resolution, try one name per playerId from page-wide JS only.
    if not order:
        tried: set[str] = set()
        for a in soup.find_all("a", href=True):
            href = a.get("href") or ""
            if "viewplayer.do" not in href.lower():
                continue
            full = urljoin(base, href)
            try:
                q = parse_qs(urlparse(full).query)
            except Exception:
                continue
            pid = (q.get("playerId") or q.get("playerid") or [None])[0]
            if pid is None or not str(pid).isdigit() or pid in tried:
                continue
            tried.add(pid)
            nm = _name_from_open_video_js_for_pid(html, pid)
            if nm and _is_usable_name(nm):
                order.append(nm)

    return order


def _settle_team_roster_page(driver, wait_seconds: float) -> None:
    """
    Wait for squad content (Cloudflare / lazy tabs / scroll). Best-effort; never raises.
    """
    timeout = max(28.0, float(wait_seconds) * 3.0)

    def _has_player_links(d) -> bool:
        s = d.page_source.lower()
        return "viewplayer.do" in s or "viewplayer" in s

    try:
        WebDriverWait(driver, min(timeout, 45.0)).until(lambda d: _has_player_links(d))
    except TimeoutException:
        logger.warning("No viewPlayer links in DOM yet after wait; continuing with scroll")

    # Some layouts hide the squad table behind a tab.
    for label in ("Squad", "Players"):
        try:
            el = driver.find_element(By.PARTIAL_LINK_TEXT, label)
            if el.is_displayed():
                el.click()
                time.sleep(1.8)
                break
        except Exception:
            continue

    time.sleep(min(3.0, max(1.0, wait_seconds * 0.5)))
    for _ in range(4):
        try:
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(0.75)
        except Exception:
            break
    try:
        driver.execute_script("window.scrollTo(0, 0);")
    except Exception:
        pass
    time.sleep(min(2.0, wait_seconds * 0.35))

    if not _has_player_links(driver):
        time.sleep(2.5)


def fetch_team_roster_player_names(
    team_url: str,
    *,
    headless: bool = True,
    wait_seconds: float = 6,
    max_retries: int = 3,
    save_debug_html: bool = False,
) -> list[str]:
    """Load viewTeam.do and return player names from roster links."""
    url = team_url.strip()
    if not is_team_roster_url(url):
        return []

    driver = create_driver(headless=headless)
    try:
        load_url(
            driver,
            url,
            wait_seconds=wait_seconds,
            max_retries=max_retries,
        )
        _settle_team_roster_page(driver, wait_seconds)
        src = driver.page_source
        names = extract_player_names_from_team_html(src, url)
        if save_debug_html and not names:
            logger.warning("No roster names parsed (debug html saving is enabled).")
        return names
    finally:
        driver.quit()
