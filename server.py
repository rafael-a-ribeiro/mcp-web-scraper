from mcp.server.fastmcp import FastMCP
from playwright.sync_api import sync_playwright
from playwright.async_api import async_playwright
from pydantic import BaseModel, Field
from typing import Optional
from urllib.parse import urlparse
import sqlite3
import json
import os
import utils
from dotenv import load_dotenv

mcp = FastMCP("WebResearcher")
# We'll use a local 'history.db' just for the scraper's deduplication logic
HISTORY_DB = "scraper_history.db"

# --- PILLAR 1: STRUCTURE (Pydantic Model) ---
class ScrapedListing(BaseModel):
    title: str
    price: float
    location: Optional[str] = "N/A"
    metadata: dict = Field(default_factory=dict)

class SalaryEntry(BaseModel):
    job_title: str
    company: Optional[str] = "Unknown"
    location: str
    salary_raw: str
    salary_value: float  # The numeric part
    currency: str        # BRL, USD, etc.
    metadata: dict

def init_history_db():
    with sqlite3.connect(HISTORY_DB) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS seen_urls (url_hash TEXT PRIMARY KEY, timestamp TEXT)")

@mcp.tool()
def scrape_smart_listing(url: str, force_refresh: bool = False) -> str:
    """
    Scrapes a listing with deduplication and cleaning.
    Set force_refresh=True to bypass the cache.
    """
    init_history_db()
    url_hash = utils.generate_url_hash(url)

    # --- PILLAR 4: EFFICIENCY (Deduplication Check) ---
    if not force_refresh:
        with sqlite3.connect(HISTORY_DB) as conn:
            exists = conn.execute("SELECT 1 FROM seen_urls WHERE url_hash = ?", (url_hash,)).fetchone()
            if exists:
                return f"SKIP: URL already processed (Hash: {url_hash}). Use force_refresh=True to re-scrape."

    # --- PILLAR 3: RELIABILITY (Error Handling & Timeout) ---
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) ...")
        page = context.new_page()
        
        try:
            # Setting a strict 30s timeout for reliability
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            
            # Simple selectors (Note: In a real scenario, these would be dynamic)
            raw_title = page.title()
            # Imagine we find a price element (placeholder logic)
            raw_price = "R$ 2.500,00" 
            
            # --- PILLAR 2: METADATA & CLEANING ---
            data = ScrapedListing(
                title=raw_title,
                price=utils.clean_currency(raw_price),
                metadata=utils.get_metadata(url)
            )

            # Log the success in deduplication table
            with sqlite3.connect(HISTORY_DB) as conn:
                conn.execute("INSERT OR REPLACE INTO seen_urls VALUES (?, ?)", 
                             (url_hash, data.metadata["scraped_at_utc"]))

            return data.model_dump_json(indent=2)

        except Exception as e:
            return f"CRITICAL ERROR: Failed to process {url}. Reason: {str(e)}"
        finally:
            browser.close()

@mcp.tool()
def inspect_page_structure(url: str) -> str:
    """
    Returns a simplified version of the page's HTML structure.
    Use this to identify CSS selectors (classes/IDs) for new scraping recipes.
    """
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        page = context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded")
            # We only grab the body and remove scripts/styles to save tokens
            content = page.evaluate("""() => {
                const clone = document.body.cloneNode(true);
                const scripts = clone.querySelectorAll('script, style, svg, path');
                scripts.forEach(s => s.remove());
                return clone.innerText.substring(0, 5000); // Inner text helps find data points
            }""")
            # Also get a list of common classes to help the agent
            classes = page.evaluate("""() => {
                return Array.from(new Set(Array.from(document.querySelectorAll('*'))
                    .map(el => el.className)
                    .filter(c => typeof c === 'string' && c.length > 0)
                    .slice(0, 50)))
            }""")
            browser.close()
            return f"TEXT SAMPLE:\n{content}\n\nCOMMON CLASSES FOUND:\n{classes}"
        except Exception as e:
            browser.close()
            return f"Error inspecting {url}: {str(e)}"

@mcp.tool()
def save_scraping_recipe(domain: str, row_selector: str, mappings: dict) -> str:
    """
    Saves or updates a scraping recipe in recipes.json.
    'mappings' should be a dictionary of {field_name: css_selector}.
    """
    RECIPE_FILE = "recipes.json"
    try:
        # Load existing
        if os.path.exists(RECIPE_FILE):
            with open(RECIPE_FILE, 'r') as f:
                recipes = json.load(f)
        else:
            recipes = {}

        # Update/Add new
        recipes[domain] = {
            "row_selector": row_selector,
            "mappings": mappings
        }

        # Save back
        with open(RECIPE_FILE, 'w') as f:
            json.dump(recipes, f, indent=2)
            
        return f"Successfully saved recipe for {domain}."
    except Exception as e:
        return f"Error saving recipe: {str(e)}"

@mcp.tool()
async def scrape_with_recipe(url: str) -> str:
    """
    Scrapes salary data from a URL using a stored recipe from recipes.json.
    Automatically detects the domain and applies the correct selectors.
    """
    # 1. Extract domain from URL dynamically
    hostname = urlparse(url).hostname or ""
    # Match against known recipe domains (e.g. 'www.glassdoor.com.br' -> 'glassdoor.com.br')
    with open("recipes.json") as f:
        recipes = json.load(f)
    
    domain = None
    for recipe_domain in recipes:
        if recipe_domain in hostname:
            domain = recipe_domain
            break
    
    if not domain:
        return f"ERROR: No recipe found for domain '{hostname}'. Available: {list(recipes.keys())}"
    
    recipe = recipes[domain]

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080}
        )
        page = await context.new_page()
        
        try:
            await page.goto(url, wait_until="networkidle", timeout=30000)
            
            # Wait for salary cards to appear
            await page.wait_for_selector(recipe["row_selector"], timeout=15000)
            
            rows = await page.query_selector_all(recipe["row_selector"])
            data_list = []
            
            for row in rows:
                extracted = {}
                for key, selector in recipe["mappings"].items():
                    el = await row.query_selector(selector)
                    if el:
                        text = await el.inner_text()
                        extracted[key] = text.strip()
                    else:
                        extracted[key] = "N/A"
                
                # --- THE CURRENCY Pillar ---
                currency_data = utils.extract_currency_info(extracted.get("salary_raw", ""))
                
                entry = SalaryEntry(
                    job_title=extracted.get("job_title", "N/A"),
                    company=extracted.get("company", "N/A"),
                    location=extracted.get("location", "N/A"),
                    salary_raw=extracted.get("salary_raw", "N/A"),
                    salary_value=currency_data["value"],
                    currency=currency_data["currency"],
                    metadata=utils.get_metadata(url)
                )
                data_list.append(entry.model_dump())
                
            return json.dumps(data_list, indent=2, ensure_ascii=False)
        
        except Exception as e:
            return f"ERROR: Failed to scrape {url}. Reason: {str(e)}"
        finally:
            await browser.close()

@mcp.tool()
def log_automation_run(task_name: str, status: str, records_processed: int, notes: str = "") -> str:
    """
    Logs the result of an automated task to the database for audit purposes.
    Status should be 'SUCCESS' or 'FAILED'.
    """
    import sqlite3
    from datetime import datetime
    
    # We'll log this into our main portfolio database
    LOG_DB = os.environ.get("PORTFOLIO_DB_PATH")
    
    try:
        with sqlite3.connect(LOG_DB) as conn:
            cursor = conn.cursor()
            # Create the logs table if it doesn't exist
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS automation_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT,
                    task_name TEXT,
                    status TEXT,
                    records_processed INTEGER,
                    notes TEXT
                )
            """)
            
            cursor.execute("""
                INSERT INTO automation_logs (timestamp, task_name, status, records_processed, notes)
                VALUES (?, ?, ?, ?, ?)
            """, (datetime.utcnow().isoformat(), task_name, status, records_processed, notes))
            
            return f"Log entry created for {task_name}."
    except Exception as e:
        return f"Error writing to log: {str(e)}"

if __name__ == "__main__":
    mcp.run()