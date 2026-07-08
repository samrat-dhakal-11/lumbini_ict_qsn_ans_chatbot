"""
Better scraper - finds actual content on lict.edu.np
"""
import requests
from bs4 import BeautifulSoup
import sqlite3
from pathlib import Path
import re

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
    return cursor.lastrowid

def scrape_page(url):
    """Scrape a single page"""
    print(f"Fetching: {url}")
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        }
        response = requests.get(url, timeout=30, headers=headers)
        if response.status_code == 200:
            print(f"  ✅ Got {len(response.text)} bytes")
            return response.text
        else:
            print(f"  ⚠️ Status: {response.status_code}")
            return None
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return None

def extract_all_content(html, url):
    """Extract ALL content from the page"""
    soup = BeautifulSoup(html, 'html.parser')
    entries = []
    
    # Remove script and style tags
    for script in soup(["script", "style"]):
        script.decompose()
    
    # Get all text
    text = soup.get_text()
    lines = (line.strip() for line in text.splitlines())
    chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
    text = ' '.join(chunk for chunk in chunks if chunk)
    
    # Split into sections by common delimiters
    sections = re.split(r'\n{2,}|\.\s+|\n', text)
    
    # Get page title
    title_tag = soup.find('title')
    page_title = title_tag.get_text(strip=True) if title_tag else "Page content"
    
    # Look for headings
    headings = soup.find_all(['h1', 'h2', 'h3', 'h4'])
    
    # Extract content under each heading
    for heading in headings:
        h_text = heading.get_text(strip=True)
        if len(h_text) < 3:
            continue
        
        # Get content until next heading
        content_parts = []
        for sibling in heading.find_next_siblings():
            if sibling.name in ['h1', 'h2', 'h3', 'h4']:
                break
            text = sibling.get_text(strip=True)
            if text and len(text) > 10:
                content_parts.append(text)
        
        if content_parts:
            content = " ".join(content_parts)[:2000]
            # Determine category
            category = 'general'
            h_lower = h_text.lower()
            if any(word in h_lower for word in ['program', 'course', 'degree', 'bachelor', 'master', 'diploma']):
                category = 'program'
            elif any(word in h_lower for word in ['faculty', 'staff', 'teacher', 'professor', 'instructor']):
                category = 'faculty'
            elif any(word in h_lower for word in ['admin', 'management', 'office', 'director', 'principal']):
                category = 'administration'
            
            entries.append({
                'category': category,
                'title': h_text[:150],
                'content': content,
                'source_url': url
            })
    
    # Also extract all paragraphs as general content
    paragraphs = soup.find_all('p')
    for p in paragraphs:
        text = p.get_text(strip=True)
        if len(text) > 30:  # Only meaningful paragraphs
            # Check if it's a program/faculty/admin mention
            category = 'general'
            text_lower = text.lower()
            if any(word in text_lower for word in ['program', 'course', 'degree', 'bachelor', 'master']):
                category = 'program'
            elif any(word in text_lower for word in ['faculty', 'staff', 'teacher', 'professor']):
                category = 'faculty'
            elif any(word in text_lower for word in ['admin', 'management', 'office', 'director']):
                category = 'administration'
            
            # Get a title from the paragraph
            title = text[:80] + ("..." if len(text) > 80 else "")
            
            entries.append({
                'category': category,
                'title': title,
                'content': text[:2000],
                'source_url': url
            })
    
    return entries

def main():
    print("=" * 60)
    print("Lumbini ICT Better Scraper")
    print("=" * 60)
    
    # Find all pages from the homepage
    homepage_html = scrape_page("https://lict.edu.np/")
    if not homepage_html:
        print("❌ Can't fetch homepage")
        return
    
    soup = BeautifulSoup(homepage_html, 'html.parser')
    
    # Find all links
    links = soup.find_all('a', href=True)
    urls = set()
    
    for link in links:
        href = link['href']
        if href.startswith('/') and not href.startswith('//'):
            full_url = f"https://lict.edu.np{href}"
            if full_url not in urls and not any(x in href for x in ['#', 'javascript', 'mailto', 'tel']):
                urls.add(full_url)
        elif href.startswith('https://lict.edu.np'):
            urls.add(href)
    
    # Add main pages
    main_pages = [
        "https://lict.edu.np/",
        "https://lict.edu.np/about",
        "https://lict.edu.np/contact",
        "https://lict.edu.np/news",
        "https://lict.edu.np/notice",
    ]
    for page in main_pages:
        urls.add(page)
    
    print(f"Found {len(urls)} unique URLs to scrape")
    print("-" * 60)
    
    total_entries = 0
    
    # Scrape each URL
    for url in list(urls)[:15]:  # Limit to 15 pages to avoid being blocked
        html = scrape_page(url)
        if html:
            entries = extract_all_content(html, url)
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
            print(f"  📝 Extracted {len(entries)} entries from {url}")
    
    print("=" * 60)
    print(f"✅ Total entries saved: {total_entries}")
    print("=" * 60)
    
    # Verify
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT category, COUNT(*) FROM knowledge_base GROUP BY category")
    results = cursor.fetchall()
    conn.close()
    
    print("\n📊 Database summary:")
    for category, count in results:
        print(f"  {category}: {count} entries")
    
    cursor.execute("SELECT COUNT(*) FROM knowledge_base")
    total = cursor.fetchone()[0]
    print(f"\nTotal: {total} entries")

if __name__ == "__main__":
    main()
