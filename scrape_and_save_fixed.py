import asyncio
import json
import sqlite3
import os
from dotenv import load_dotenv

from server import scrape_with_recipe

load_dotenv()
DB_PATH = os.environ.get("PORTFOLIO_DB_PATH", r"C:\Users\T-Gamer\Projetos_IA\mcp-sqlite-manager\my_portfolio_data.db")

async def main():
    print("Scraping BuiltIn...")
    result_json = await scrape_with_recipe("https://builtin.com/salaries/us/data-engineer")
    
    if "ERROR:" in result_json:
        print(f"Scraper failed: {result_json}")
        return
        
    data = json.loads(result_json)
    print(f"Scraped {len(data)} records. Saving to {DB_PATH}...")
    
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        count = 0
        for entry in data:
            cursor.execute("""
                INSERT INTO salary_benchmarks 
                (job_title, company, location, salary_raw, salary_value, currency, source)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                entry.get("job_title", ""),
                entry.get("company", ""),
                entry.get("location", ""),
                entry.get("salary_raw", ""),
                entry.get("salary_value", 0.0),
                entry.get("currency", "USD"),
                entry.get("metadata", {}).get("source", "builtin.com")
            ))
            count += 1
        conn.commit()
    print(f"Successfully saved {count} records into salary_benchmarks.")

if __name__ == "__main__":
    asyncio.run(main())
