"""
Simple scraper using requests only (no Selenium)
"""
import requests
from bs4 import BeautifulSoup
import json
import sqlite3
from pathlib import Path

# Database path
DB_PATH = Path(__file__).resolve().parent / "database" / "lumbini_ict.db"

def save_to_db(category, title, content, source_url):
    """Save entry to database"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO knowledge_base (category, title, content, source_url)
        VALUES (?, ?, ?, ?)
    """, (category, title, content, source_url))
    conn.commit()
    conn.close()

def scrape_page(url):
    """Scrape a single page"""
    print(f"Fetching: {url}")
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        }
        response = requests.get(url, timeout=30, headers=headers)
        response.raise_for_status()
        print(f"  ✅ Got {len(response.text)} bytes")
        return response.text
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return None

def extract_content(html, url):
    """Extract content from HTML"""
    soup = BeautifulSoup(html, 'html.parser')
    entries = []
    
    # Get page title
    title = soup.find('title')
    if title:
        entries.append({
            'category': 'general',
            'title': f"Page: {title.get_text(strip=True)}",
            'content': soup.get_text(strip=True)[:2000],
            'source_url': url
        })
    
    # Extract all headings with their content
    for heading in soup.find_all(['h1', 'h2', 'h3']):
        h_text = heading.get_text(strip=True)
        if len(h_text) < 3:
            continue
            
        # Get content under this heading
        content_parts = []
        next_elem = heading.find_next_sibling()
        count = 0
        while next_elem and count < 5:
            if next_elem.name in ['p', 'div', 'ul', 'ol']:
                text = next_elem.get_text(strip=True)
                if text and len(text) > 10:
                    content_parts.append(text)
                    count += 1
            elif next_elem.name in ['h1', 'h2', 'h3']:
                break
            next_elem = next_elem.find_next_sibling()
        
        if content_parts:
            content = " ".join(content_parts)[:2000]
            entries.append({
                'category': 'general',
                'title': h_text[:150],
                'content': content,
                'source_url': url
            })
    
    return entries

def main():
    print("=" * 60)
    print("Lumbini ICT Simple Scraper (No Selenium)")
    print("=" * 60)
    
    urls = [
        "https://lict.edu.np/",
        "https://lict.edu.np/programs",
        "https://lict.edu.np/faculty",
        "https://lict.edu.np/administration",
        "https://lict.edu.np/about",
    ]
    
    total_entries = 0
    
    for url in urls:
        html = scrape_page(url)
        if html:
            entries = extract_content(html, url)
            for entry in entries:
                try:
                    save_to_db(
                        entry['category'],
                        entry['title'],
                        entry['content'],
                        entry['source_url']
                    )
                    total_entries += 1
                except Exception as e:
                    print(f"  ❌ Failed to save: {e}")
            print(f"  📝 Extracted {len(entries)} entries")
    
    print("=" * 60)
    print(f"✅ Total entries saved: {total_entries}")
    print("=" * 60)
    
    # Verify
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM knowledge_base")
    count = cursor.fetchone()[0]
    conn.close()
    print(f"📊 Database now has {count} entries")

if __name__ == "__main__":
    main()
