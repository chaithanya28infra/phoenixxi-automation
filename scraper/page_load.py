"""
Selenium page loads with retries, backoff, and logging.
"""

from __future__ import annotations

import logging
import time

from selenium.common.exceptions import TimeoutException, WebDriverException

logger = logging.getLogger(__name__)


def load_url(
    driver,
    url: str,
    *,
    wait_seconds: float,
    max_retries: int = 3,
    page_load_timeout: int = 60,
) -> None:
    """Navigate to url, sleep for rendering, retry on transient failures."""
    last: Exception | None = None
    for attempt in range(max(1, max_retries)):
        try:
            driver.set_page_load_timeout(page_load_timeout)
            driver.get(url)
            time.sleep(wait_seconds)
            logger.info("Loaded %s (attempt %s)", url[:120], attempt + 1)
            return
        except (TimeoutException, WebDriverException) as e:
            last = e
            backoff = 1.5 + attempt * 2.0
            logger.warning(
                "Page load failed attempt=%s url=%s err=%s backoff=%ss",
                attempt + 1,
                url[:120],
                e,
                backoff,
            )
            time.sleep(backoff)
    assert last is not None
    raise last
