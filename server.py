from mcp.server.fastmcp import FastMCP
from playwright.sync_api import sync_playwright

mcp = FastMCP("WebResearcher")

@mcp.tool()
def scrape_article(url: str) -> str:
    """
    Navigates to a URL and extracts the main text content.
    Useful for researching news, documentation, or job listings.
    """
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            page.goto(url, wait_until="networkidle")
            # We target the 'body' but you could use 'main' or 'article' 
            # for cleaner data in your portfolio projects.
            content = page.inner_text("body")
            browser.close()
            return content[:5000]  # Limit to avoid token overflow
        except Exception as e:
            browser.close()
            return f"Error scraping {url}: {str(e)}"

if __name__ == "__main__":
    mcp.run()