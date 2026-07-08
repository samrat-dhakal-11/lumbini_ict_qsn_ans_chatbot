"""
data_pipeline/scraper.py
-------------------------
Hybrid scraper for https://lict.edu.np/.

Strategy:
    * `StaticScraper` uses `requests` + BeautifulSoup for pages that are
      fully server-rendered (fast, low overhead).
    * `DynamicScraper` uses Selenium (headless Chrome by default) for
      pages/components that require JavaScript execution (e.g. tabbed
      faculty listings, infinite-scroll notices, JS-rendered menus).
    * `HybridScraper` orchestrates both, falling back to Selenium only
      when a static fetch appears to be missing expected content
      (a common signal of JS-rendered pages).

All network/browser operations are wrapped in error handling so a
single failed page does not crash the entire pipeline run.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import List, Optional

import requests
from bs4 import BeautifulSoup

from config.settings import settings

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 15
REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; LumbiniICTBot/1.0; "
        "+https://lict.edu.np/) research-and-institutional-use"
    )
}


@dataclass
class ScrapedPage:
    """Container for a single scraped page's raw content."""

    url: str
    html: str
    rendered_with_js: bool


class StaticScraper:
    """Fetches and parses server-rendered HTML pages."""

    def fetch(self, url: str) -> Optional[ScrapedPage]:
        """
        Fetch a URL with `requests`.

        Args:
            url: Absolute URL to fetch.

        Returns:
            ScrapedPage on success, or None if the request failed.
        """
        try:
            response = requests.get(
                url, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT_SECONDS
            )
            response.raise_for_status()
            return ScrapedPage(url=url, html=response.text, rendered_with_js=False)
        except requests.RequestException as exc:
            logger.warning("Static fetch failed for %s: %s", url, exc)
            return None

    @staticmethod
    def looks_incomplete(html: str, min_text_length: int = 200) -> bool:
        """
        Heuristic to detect JS-dependent pages: if the visible text is
        suspiciously short, the page likely relies on client-side
        rendering and should be retried with Selenium.
        """
        soup = BeautifulSoup(html, "html.parser")
        visible_text = soup.get_text(strip=True)
        return len(visible_text) < min_text_length


class DynamicScraper:
    """Fetches JavaScript-rendered pages using headless Selenium/Chrome."""

    def __init__(self) -> None:
        self._driver = None  # lazily initialized to avoid overhead if unused

    def _get_driver(self):
        """Lazily construct a headless Chrome WebDriver instance."""
        if self._driver is not None:
            return self._driver

        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service

        options = Options()
        if settings.SELENIUM_HEADLESS:
            options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument(f"user-agent={REQUEST_HEADERS['User-Agent']}")

        service = (
            Service(executable_path=settings.SELENIUM_DRIVER_PATH)
            if settings.SELENIUM_DRIVER_PATH
            else Service()
        )

        self._driver = webdriver.Chrome(service=service, options=options)
        return self._driver

    def fetch(self, url: str, wait_seconds: float = 3.0) -> Optional[ScrapedPage]:
        """
        Fetch a URL with Selenium, allowing time for JS to render.

        Args:
            url: Absolute URL to fetch.
            wait_seconds: Fixed wait for JS rendering. For production
                use, prefer explicit `WebDriverWait` on known selectors
                over a fixed sleep.

        Returns:
            ScrapedPage on success, or None on failure.
        """
        try:
            driver = self._get_driver()
            driver.get(url)
            time.sleep(wait_seconds)  # simple wait; replace with WebDriverWait in prod
            html = driver.page_source
            return ScrapedPage(url=url, html=html, rendered_with_js=True)
        except Exception as exc:  # noqa: BLE001 - Selenium raises many exception types
            logger.error("Dynamic fetch failed for %s: %s", url, exc)
            return None

    def close(self) -> None:
        """Release the underlying WebDriver, if one was created."""
        if self._driver is not None:
            try:
                self._driver.quit()
            except Exception:  # noqa: BLE001
                logger.exception("Error while closing Selenium driver.")
            finally:
                self._driver = None


class HybridScraper:
    """
    Orchestrates static-first scraping with a Selenium fallback for
    pages that appear to require JavaScript rendering.
    """

    def __init__(self) -> None:
        self.static = StaticScraper()
        self.dynamic = DynamicScraper()

    def scrape(self, url: str) -> Optional[ScrapedPage]:
        """
        Scrape a single URL, preferring the cheaper static path.

        Args:
            url: Absolute URL to scrape.

        Returns:
            ScrapedPage, or None if both strategies failed.
        """
        page = self.static.fetch(url)
        if page and not StaticScraper.looks_incomplete(page.html):
            return page

        logger.info("Falling back to Selenium for %s", url)
        return self.dynamic.fetch(url)

    def scrape_many(self, urls: List[str]) -> List[ScrapedPage]:
        """Scrape multiple URLs, skipping any that fail outright."""
        results: List[ScrapedPage] = []
        for url in urls:
            page = self.scrape(url)
            if page:
                results.append(page)
            else:
                logger.warning("Skipping %s after both strategies failed.", url)
        return results

    def close(self) -> None:
        """Clean up any browser resources held by the dynamic scraper."""
        self.dynamic.close()

    def __enter__(self) -> "HybridScraper":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()


if __name__ == "__main__":
    # Example manual run: `python -m data_pipeline.scraper`
    target_urls = [
        settings.SCRAPE_BASE_URL,
    ]
    with HybridScraper() as scraper:
        pages = scraper.scrape_many(target_urls)
        for p in pages:
            logger.info(
                "Fetched %s (js_rendered=%s, %d bytes)",
                p.url, p.rendered_with_js, len(p.html),
            )
