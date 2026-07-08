"""
scripts/run_scraper.py
------------------------
Run the complete data pipeline: scrape, transform, and persist.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import settings
from data_pipeline.scraper import HybridScraper
from data_pipeline.transformer import build_normalized_site, save_json, persist_to_knowledge_base

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def main():
    """Run the complete data pipeline."""
    logger.info("Starting data pipeline...")
    logger.info(f"Scraping base URL: {settings.SCRAPE_BASE_URL}")
    
    urls_to_scrape = [
        settings.SCRAPE_BASE_URL,
        f"{settings.SCRAPE_BASE_URL}/programs",
        f"{settings.SCRAPE_BASE_URL}/faculty",
        f"{settings.SCRAPE_BASE_URL}/administration",
        f"{settings.SCRAPE_BASE_URL}/about",
        f"{settings.SCRAPE_BASE_URL}/contact",
        f"{settings.SCRAPE_BASE_URL}/notice",
        f"{settings.SCRAPE_BASE_URL}/news",
    ]
    
    # Scrape all URLs
    with HybridScraper() as scraper:
        pages = scraper.scrape_many(urls_to_scrape)
    
    if not pages:
        logger.error("No pages were scraped. Check your internet connection and the website URL.")
        return
    
    logger.info(f"Successfully scraped {len(pages)} pages")
    
    # Transform scraped pages into normalized site
    site = build_normalized_site(pages)
    
    # Save JSON
    json_path = save_json(site)
    logger.info(f"JSON saved to: {json_path}")
    
    # Persist to database
    count = persist_to_knowledge_base(site)
    logger.info(f"Persisted {count} entries to knowledge_base")
    
    # Print summary
    logger.info("Summary:")
    logger.info(f"  - Programs: {len(site.programs)}")
    logger.info(f"  - Faculty: {len(site.faculty)}")
    logger.info(f"  - Administration: {len(site.administration)}")
    
    if count == 0:
        logger.warning("No entries were persisted. The website structure may have changed or the selectors need updating.")
        logger.info("Try inspecting the website at https://lict.edu.np/ and updating the CSS selectors in transformer.py")

if __name__ == "__main__":
    main()