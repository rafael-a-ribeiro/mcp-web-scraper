import re
import hashlib
from datetime import datetime

def clean_currency(price_str: str) -> float:
    """Converts 'R$ 1.500.000,00' or '$1,200.50' to a clean float."""
    if not price_str: return 0.0
    # Remove everything except digits, commas, and dots
    clean_str = re.sub(r'[^\d,.]', '', price_str)
    
    # Handle Brazilian format (1.200,50 -> 1200.50)
    if ',' in clean_str and '.' in clean_str:
        clean_str = clean_str.replace('.', '').replace(',', '.')
    elif ',' in clean_str: # Simple decimal comma
        clean_str = clean_str.replace(',', '.')
        
    try:
        return float(clean_str)
    except ValueError:
        return 0.0

def generate_url_hash(url: str) -> str:
    """Creates a unique ID for a URL to prevent duplicate processing."""
    return hashlib.md5(url.encode('utf-8')).hexdigest()

def get_metadata(url: str) -> dict:
    """Generates standard DE audit fields."""
    return {
        "source_url": url,
        "url_hash": generate_url_hash(url),
        "scraped_at_utc": datetime.utcnow().isoformat(),
        "format_version": "1.0"
    }

def extract_currency_info(price_str: str) -> dict:
    """
    Analyzes a string to extract both the numeric value and the currency type.
    Handles formats like:
      - 'R$ 5.000'    -> {'value': 5000.0, 'currency': 'BRL'}
      - 'R$ 6 mil'    -> {'value': 6000.0, 'currency': 'BRL'}  (Glassdoor)
      - 'R$ 11 mil'   -> {'value': 11000.0, 'currency': 'BRL'} (Glassdoor)
      - '$120,000/yr' -> {'value': 120000.0, 'currency': 'USD'}
    """
    if not price_str:
        return {"value": 0.0, "currency": "UNKNOWN"}

    # Identify Currency
    currency = "USD"  # Default
    if "R$" in price_str or "BRL" in price_str:
        currency = "BRL"
    elif "€" in price_str or "EUR" in price_str:
        currency = "EUR"
    elif "£" in price_str:
        currency = "GBP"

    # Handle Glassdoor "mil" format: "R$ 6 mil", "R$ 11 mil"
    mil_match = re.search(r'(\d+(?:[.,]\d+)?)\s*mil', price_str, re.IGNORECASE)
    if mil_match:
        num_str = mil_match.group(1).replace(',', '.')
        try:
            value = float(num_str) * 1000
        except ValueError:
            value = 0.0
        return {"value": value, "currency": currency}

    # Clean the numeric value (standard format)
    clean_str = re.sub(r'[^\d,.]', '', price_str)
    
    # Handle Brazilian format (1.200,50 -> 1200.50)
    if ',' in clean_str and '.' in clean_str:
        clean_str = clean_str.replace('.', '').replace(',', '.')
    elif ',' in clean_str:
        clean_str = clean_str.replace(',', '.')
        
    try:
        value = float(clean_str)
    except ValueError:
        value = 0.0

    return {"value": value, "currency": currency}