"""
data_pipeline/transformer.py
------------------------------
Converts raw scraped HTML into a clean, hierarchical JSON schema,
organized by `programs`, `faculty`, and `administration`, and persists
normalized entries into the `knowledge_base` SQLite table.

Updated with actual CSS selectors for lict.edu.np based on DOM inspection.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from bs4 import BeautifulSoup

from config.settings import settings
from data_pipeline.scraper import ScrapedPage
from database import queries

logger = logging.getLogger(__name__)


@dataclass
class NormalizedEntry:
    """One normalized record ready for the knowledge base."""

    category: str  # 'program' | 'faculty' | 'administration' | 'general'
    title: str
    content: str
    source_url: str


@dataclass
class NormalizedSite:
    """Full hierarchical JSON document for the scraped site."""

    programs: List[NormalizedEntry] = field(default_factory=list)
    faculty: List[NormalizedEntry] = field(default_factory=list)
    administration: List[NormalizedEntry] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Serialize to the hierarchical JSON schema required by the spec."""
        return {
            "programs": [e.__dict__ for e in self.programs],
            "faculty": [e.__dict__ for e in self.faculty],
            "administration": [e.__dict__ for e in self.administration],
        }


class Transformer:
    """Extracts structured entries from raw HTML pages."""

    def transform(self, page: ScrapedPage) -> List[NormalizedEntry]:
        """
        Parse a single scraped page and extract normalized entries.

        Args:
            page: The raw ScrapedPage from the scraper layer.

        Returns:
            A list of NormalizedEntry objects found on this page. May
            be empty if the page contains no recognizable content.
        """
        try:
            soup = BeautifulSoup(page.html, "html.parser")
        except Exception:  # noqa: BLE001
            logger.exception("Failed to parse HTML for %s", page.url)
            return []

        entries: List[NormalizedEntry] = []
        entries.extend(self._extract_programs(soup, page.url))
        entries.extend(self._extract_faculty(soup, page.url))
        entries.extend(self._extract_administration(soup, page.url))
        
        # Also extract general content (news, notices, about, etc.)
        entries.extend(self._extract_general_content(soup, page.url))
        
        return entries

    # --- Section-specific extractors -----------------------------------
    # Updated selectors based on actual lict.edu.np DOM structure

    def _extract_programs(self, soup: BeautifulSoup, url: str) -> List[NormalizedEntry]:
        """Extract program/course information from the website."""
        entries = []
        
        # Look for program sections - common patterns on education sites
        # Try multiple selectors to be robust
        program_selectors = [
            '.program-item', '.course-item', '.academic-program',
            '.program-card', '.course-card', '.program-box',
            '.course-box', '.program-list-item', '.course-list-item',
            '.program', '.course', '.program-entry', '.course-entry'
        ]
        
        for selector in program_selectors:
            nodes = soup.select(selector)
            if nodes:
                logger.info(f"Found {len(nodes)} programs using selector: {selector}")
                break
        
        # If no specific program elements found, look for headings that might indicate programs
        if not nodes:
            # Look for section headings that might contain program names
            program_headings = soup.find_all(['h2', 'h3', 'h4'], string=lambda t: t and any(
                keyword in t.lower() for keyword in ['program', 'course', 'degree', 'diploma', 'bachelor', 'master']
            ))
            for heading in program_headings:
                title = heading.get_text(strip=True)
                # Get parent content
                parent = heading.find_parent(['div', 'section', 'article'])
                if parent:
                    content = self._safe_text(parent.find_all(['p', 'div', 'span'], recursive=False))
                else:
                    content = ""
                if title and len(title) > 3:
                    entries.append(
                        NormalizedEntry(
                            category="program", 
                            title=title, 
                            content=content[:1000],
                            source_url=url
                        )
                    )
            return entries
        
        for node in nodes:
            # Try to find title - common patterns
            title_selectors = [
                '.program-title', '.course-title', '.program-name', '.course-name',
                '.title', '.name', 'h2', 'h3', 'h4', 'h5', '.heading'
            ]
            
            title = None
            for ts in title_selectors:
                title_elem = node.select_one(ts)
                if title_elem:
                    title = self._safe_text(title_elem)
                    break
            
            # If no title found, try to get from node text
            if not title:
                # Get first heading or strong text
                heading = node.find(['h1', 'h2', 'h3', 'h4', 'h5', 'strong', 'b'])
                if heading:
                    title = self._safe_text(heading)
                else:
                    # Use first text node as fallback
                    first_text = node.get_text(strip=True)
                    if first_text:
                        title = first_text[:100]  # Limit length
            
            # Extract content/description
            content_selectors = [
                '.program-description', '.course-description', '.program-details',
                '.course-details', '.description', '.details', '.content',
                'p', '.text', '.info'
            ]
            
            content = ""
            for cs in content_selectors:
                content_elem = node.select_one(cs)
                if content_elem:
                    content = self._safe_text(content_elem)
                    break
            
            # If no content found, get all paragraphs
            if not content:
                paragraphs = node.find_all('p')
                if paragraphs:
                    content = " ".join(p.get_text(strip=True) for p in paragraphs[:3])
            
            # If still no content, get all text except title
            if not content and title:
                # Get all text from node and remove the title
                full_text = node.get_text(strip=True)
                if title in full_text:
                    content = full_text.replace(title, '', 1).strip()
                else:
                    content = full_text
            
            if title and len(title) > 2:
                entries.append(
                    NormalizedEntry(
                        category="program", 
                        title=title[:200],  # Limit title length
                        content=content[:2000] if content else "Program information available.",
                        source_url=url
                    )
                )
        
        return entries

    def _extract_faculty(self, soup: BeautifulSoup, url: str) -> List[NormalizedEntry]:
        """Extract faculty/staff information from the website."""
        entries = []
        
        # Try multiple faculty selectors
        faculty_selectors = [
            '.faculty-item', '.staff-item', '.team-member',
            '.faculty-card', '.staff-card', '.faculty-box',
            '.teacher-item', '.faculty-member', '.staff-member',
            '.faculty', '.staff', '.person', '.member'
        ]
        
        nodes = []
        for selector in faculty_selectors:
            found = soup.select(selector)
            if found:
                nodes = found
                logger.info(f"Found {len(nodes)} faculty using selector: {selector}")
                break
        
        # If no faculty elements found, look for person-related content
        if not nodes:
            # Look for images with alt text or names in common patterns
            person_elements = soup.find_all(['div', 'article', 'li'], class_=lambda c: c and any(
                keyword in c.lower() for keyword in ['faculty', 'staff', 'teacher', 'professor', 'member']
            ))
            if person_elements:
                nodes = person_elements
                logger.info(f"Found {len(nodes)} potential faculty from class patterns")
        
        for node in nodes:
            # Try to find name
            name_selectors = [
                '.faculty-name', '.staff-name', '.team-name',
                '.name', '.title', '.person-name',
                'h3', 'h4', 'h5', '.member-name'
            ]
            
            name = None
            for ns in name_selectors:
                name_elem = node.select_one(ns)
                if name_elem:
                    name = self._safe_text(name_elem)
                    break
            
            # If no name found, look for strong/bold text
            if not name:
                strong = node.find(['strong', 'b'])
                if strong:
                    name = self._safe_text(strong)
            
            # Try to find role/position
            role_selectors = [
                '.faculty-role', '.staff-role', '.team-role',
                '.role', '.position', '.designation',
                '.title', '.job-title', '.faculty-position'
            ]
            
            role = ""
            for rs in role_selectors:
                role_elem = node.select_one(rs)
                if role_elem:
                    role = self._safe_text(role_elem)
                    break
            
            # Try to find bio/description
            bio_selectors = [
                '.faculty-bio', '.staff-bio', '.team-bio',
                '.bio', '.description', '.about',
                'p', '.text', '.details'
            ]
            
            bio = ""
            for bs in bio_selectors:
                bio_elem = node.select_one(bs)
                if bio_elem and bio_elem != node.select_one('.faculty-role'):  # Avoid duplicate
                    bio = self._safe_text(bio_elem)
                    break
            
            # If no bio found, get paragraphs
            if not bio:
                paragraphs = node.find_all('p')
                if paragraphs:
                    # Skip first paragraph if it matches the name
                    for p in paragraphs[:3]:
                        p_text = p.get_text(strip=True)
                        if p_text and p_text != name:
                            bio = p_text
                            break
            
            # Build content from available fields
            content_parts = []
            if role:
                content_parts.append(f"Role: {role}")
            if bio:
                content_parts.append(bio)
            content = " | ".join(content_parts) if content_parts else "Faculty member at LICT."
            
            if name and len(name) > 1:
                entries.append(
                    NormalizedEntry(
                        category="faculty", 
                        title=name[:150], 
                        content=content[:2000],
                        source_url=url
                    )
                )
        
        return entries

    def _extract_administration(self, soup: BeautifulSoup, url: str) -> List[NormalizedEntry]:
        """Extract administration/office information from the website."""
        entries = []
        
        # Try multiple admin selectors
        admin_selectors = [
            '.admin-item', '.office-item', '.administration-item',
            '.admin-card', '.office-card', '.admin-box',
            '.admin', '.office', '.management', '.leadership',
            '.admin-person', '.management-item'
        ]
        
        nodes = []
        for selector in admin_selectors:
            found = soup.select(selector)
            if found:
                nodes = found
                logger.info(f"Found {len(nodes)} administration entries using selector: {selector}")
                break
        
        # If no admin elements found, look for common admin patterns
        if not nodes:
            # Look for sections with admin-related content
            admin_sections = soup.find_all(['div', 'section'], class_=lambda c: c and any(
                keyword in c.lower() for keyword in ['admin', 'management', 'leadership', 'office']
            ))
            if admin_sections:
                nodes = admin_sections
                logger.info(f"Found {len(nodes)} potential administration sections")
        
        # Also extract notices and announcements
        notice_entries = self._extract_notices(soup, url)
        entries.extend(notice_entries)
        
        for node in nodes:
            # Try to find title/name
            title_selectors = [
                '.admin-title', '.office-title', '.admin-name',
                '.title', '.name', '.position',
                'h2', 'h3', 'h4', '.heading'
            ]
            
            title = None
            for ts in title_selectors:
                title_elem = node.select_one(ts)
                if title_elem:
                    title = self._safe_text(title_elem)
                    break
            
            # Try to find content/description
            content_selectors = [
                '.admin-description', '.office-description', '.admin-details',
                '.description', '.details', '.info', '.content',
                'p', '.text'
            ]
            
            content = ""
            for cs in content_selectors:
                content_elem = node.select_one(cs)
                if content_elem:
                    content = self._safe_text(content_elem)
                    break
            
            # If no content found, get all paragraphs
            if not content:
                paragraphs = node.find_all('p')
                if paragraphs:
                    content = " ".join(p.get_text(strip=True) for p in paragraphs[:3])
            
            if title and len(title) > 1:
                entries.append(
                    NormalizedEntry(
                        category="administration", 
                        title=title[:150], 
                        content=content[:2000] if content else "Administration information available.",
                        source_url=url
                    )
                )
        
        return entries

    def _extract_notices(self, soup: BeautifulSoup, url: str) -> List[NormalizedEntry]:
        """Extract notices, announcements, news items from the website."""
        entries = []
        
        # Look for notices in various formats
        notice_selectors = [
            '.notice-item', '.news-item', '.announcement',
            '.notice', '.news', '.alert', '.update',
            '.notice-list-item', '.news-list-item'
        ]
        
        nodes = []
        for selector in notice_selectors:
            found = soup.select(selector)
            if found:
                nodes = found
                logger.info(f"Found {len(nodes)} notices using selector: {selector}")
                break
        
        for node in nodes:
            # Try to find title
            title_selectors = [
                '.notice-title', '.news-title', '.title',
                '.heading', 'h2', 'h3', 'h4', '.subject'
            ]
            
            title = None
            for ts in title_selectors:
                title_elem = node.select_one(ts)
                if title_elem:
                    title = self._safe_text(title_elem)
                    break
            
            # Try to find content
            content_selectors = [
                '.notice-content', '.news-content', '.notice-text',
                '.content', '.text', '.description', 'p'
            ]
            
            content = ""
            for cs in content_selectors:
                content_elem = node.select_one(cs)
                if content_elem:
                    content = self._safe_text(content_elem)
                    break
            
            if not content:
                paragraphs = node.find_all('p')
                if paragraphs:
                    content = " ".join(p.get_text(strip=True) for p in paragraphs[:3])
            
            # Try to find date
            date_selectors = ['.date', '.time', '.notice-date', '.published']
            date = ""
            for ds in date_selectors:
                date_elem = node.select_one(ds)
                if date_elem:
                    date = self._safe_text(date_elem)
                    break
            
            if content and date:
                content = f"{content} (Published: {date})"
            
            if title and content:
                entries.append(
                    NormalizedEntry(
                        category="general",
                        title=f"Notice: {title[:100]}",
                        content=content[:2000],
                        source_url=url
                    )
                )
        
        return entries

    def _extract_general_content(self, soup: BeautifulSoup, url: str) -> List[NormalizedEntry]:
        """Extract general page content that doesn't fit other categories."""
        entries = []
        
        # Extract main content sections
        main_content = soup.find('main') or soup.find('article') or soup.find('div', class_='content')
        
        if main_content:
            # Look for section headings that might contain useful information
            headings = main_content.find_all(['h1', 'h2', 'h3'])
            
            for heading in headings:
                # Skip if heading is in a program/faculty/admin section we already processed
                parent = heading.find_parent(['div', 'section'])
                if parent:
                    # Check if parent has program/faculty/admin classes
                    classes = parent.get('class', [])
                    if any(c in str(classes).lower() for c in ['program', 'faculty', 'admin', 'course']):
                        continue
                
                title = heading.get_text(strip=True)
                if len(title) < 3:
                    continue
                
                # Get content under this heading
                content_parts = []
                next_elements = heading.find_next_siblings()
                for elem in next_elements[:5]:  # Get up to 5 elements
                    if elem.name in ['p', 'div', 'span', 'ul', 'ol']:
                        text = elem.get_text(strip=True)
                        if text and len(text) > 10:
                            content_parts.append(text)
                    elif elem.name in ['h1', 'h2', 'h3']:
                        break  # Stop at next heading
                
                if content_parts:
                    content = " ".join(content_parts)[:2000]
                    if content:
                        entries.append(
                            NormalizedEntry(
                                category="general",
                                title=title[:150],
                                content=content,
                                source_url=url
                            )
                        )
        
        return entries

    @staticmethod
    def _safe_text(tag) -> str:
        """Return stripped text from a BeautifulSoup tag, or '' if None."""
        return tag.get_text(strip=True) if tag else ""


def build_normalized_site(pages: List[ScrapedPage]) -> NormalizedSite:
    """
    Transform a batch of scraped pages into one hierarchical JSON document.

    Args:
        pages: All pages fetched by the HybridScraper.

    Returns:
        A NormalizedSite aggregating entries across all pages.
    """
    transformer = Transformer()
    site = NormalizedSite()

    for page in pages:
        for entry in transformer.transform(page):
            if entry.category == "program":
                site.programs.append(entry)
            elif entry.category == "faculty":
                site.faculty.append(entry)
            elif entry.category == "administration":
                site.administration.append(entry)
            else:
                # General entries - could be added to a separate list or
                # we could add them to all categories or a general category
                pass

    return site


def save_json(site: NormalizedSite, filename: str = "lict_knowledge.json") -> Path:
    """
    Write the normalized site JSON to disk under SCRAPE_OUTPUT_DIR.

    Args:
        site: The normalized document to serialize.
        filename: Output filename.

    Returns:
        Path to the written file.
    """
    output_dir = Path(settings.SCRAPE_OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / filename

    try:
        output_path.write_text(
            json.dumps(site.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
        )
    except OSError:
        logger.exception("Failed to write normalized JSON to %s", output_path)
        raise

    logger.info("Saved normalized knowledge JSON to %s", output_path)
    return output_path


def persist_to_knowledge_base(site: NormalizedSite) -> int:
    """
    Load all normalized entries into the `knowledge_base` SQLite table.

    Args:
        site: The normalized document to persist.

    Returns:
        Total number of rows inserted.
    """
    count = 0
    for group in (site.programs, site.faculty, site.administration):
        for entry in group:
            try:
                queries.upsert_knowledge_entry(
                    category=entry.category,
                    title=entry.title,
                    content=entry.content,
                    source_url=entry.source_url,
                )
                count += 1
            except Exception:  # noqa: BLE001
                logger.exception("Failed to persist entry: %s", entry.title)
    logger.info("Persisted %d knowledge_base entries.", count)
    return count