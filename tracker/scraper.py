import json
import re
import urllib.parse
import requests
from bs4 import BeautifulSoup

try:
    from fake_useragent import UserAgent
    _UA = UserAgent()
    def _headers():
        return {"User-Agent": _UA.random, "Accept-Language": "en-US,en;q=0.9"}
except Exception:
    def _headers():
        return {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

_MIN_BODY = 2000  # bytes — below this we assume JS rendering is needed

# Site-specific CSS selectors for the price element, keyed by hostname.
# Add a new entry here whenever a new site is added to price_drop watchlist.
SITE_SELECTORS = {
    "www.aritzia.com": [
        "[data-test='product-price']",
        "[class*='price__reg']",
        "[class*='Price_reg']",
        "[class*='ProductPrice']",
        "span[class*='price']",
    ],
    "bananarepublic.gapcanada.ca": [
        "[data-testid='product-price']",
        "[data-testid='price']",
        "span[itemprop='price']",
        "[class*='product-price']",
        "[class*='ProductPrice']",
    ],
    "www.bananarepublic.com": [
        "[data-testid='product-price']",
        "span[itemprop='price']",
        "[class*='product-price']",
    ],
    # Amazon — kept as reference; JSON-LD / regex usually work better
    "www.amazon.com": [
        "span.a-price > span.a-offscreen",
        "#priceblock_ourprice",
        "#priceblock_dealprice",
        "[data-asin-price]",
    ],
}


def fetch_price(url: str) -> float | None:
    """Return the current price for a single product URL, or None if not found."""
    hostname = urllib.parse.urlparse(url).hostname or ""

    # Tier 1: plain requests
    price = _fetch_with_requests(url, hostname)
    if price is not None:
        return price

    # Tier 2: playwright fallback for JS-rendered pages
    print("  [scraper] requests found no price, trying playwright...")
    return _fetch_with_playwright(url, hostname)


def _fetch_with_requests(url: str, hostname: str) -> float | None:
    try:
        resp = requests.get(url, headers=_headers(), timeout=15)
        resp.raise_for_status()
    except Exception as e:
        print(f"  [scraper] fetch failed: {e}")
        return None

    if len(resp.content) < _MIN_BODY:
        return None  # likely a JS shell — let playwright handle it

    return _parse_price_from_html(resp.text, hostname)


def _fetch_with_playwright(url: str, hostname: str) -> float | None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("  [scraper] playwright not installed; install with: pip install playwright && playwright install chromium")
        return None

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(user_agent=_headers()["User-Agent"])
            page.goto(url, wait_until="networkidle", timeout=30000)
            html = page.content()
            browser.close()
        return _parse_price_from_html(html, hostname)
    except Exception as e:
        print(f"  [scraper] playwright failed: {e}")
        return None


def _parse_price_from_html(html: str, hostname: str) -> float | None:
    soup = BeautifulSoup(html, "lxml")

    return (
        _from_json_ld(soup)
        or _from_meta(soup)
        or _from_site_selectors(soup, hostname)
        or _from_css(soup)
        or _from_regex(html)
    )


def _from_site_selectors(soup: BeautifulSoup, hostname: str) -> float | None:
    selectors = SITE_SELECTORS.get(hostname, [])
    for selector in selectors:
        tag = soup.select_one(selector)
        if tag:
            val = tag.get("content") or tag.get("data-price") or tag.get_text()
            price = _parse_price(val)
            if price is not None:
                return price
    return None


def _from_json_ld(soup: BeautifulSoup) -> float | None:
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
            offers = None
            if isinstance(data, list):
                for item in data:
                    offers = item.get("offers")
                    if offers:
                        break
            else:
                offers = data.get("offers")
            if isinstance(offers, list):
                offers = offers[0]
            if offers and "price" in offers:
                return float(offers["price"])
        except Exception:
            continue
    return None


def _from_meta(soup: BeautifulSoup) -> float | None:
    for attrs in [
        {"itemprop": "price"},
        {"property": "og:price:amount"},
        {"name": "twitter:data1"},
    ]:
        tag = soup.find("meta", attrs=attrs)
        if tag:
            val = tag.get("content") or tag.get("data-price") or ""
            price = _parse_price(val)
            if price is not None:
                return price
    return None


def _from_css(soup: BeautifulSoup) -> float | None:
    candidates = [
        soup.find(attrs={"itemprop": "price"}),
        soup.find(class_=re.compile(r"\bprice\b", re.I)),
        soup.find(id=re.compile(r"\bprice\b", re.I)),
        soup.find("span", class_=re.compile(r"a-price", re.I)),
        soup.find(attrs={"data-price": True}),
    ]
    for tag in candidates:
        if tag is None:
            continue
        val = tag.get("data-price") or tag.get("content") or tag.get_text()
        price = _parse_price(val)
        if price is not None:
            return price
    return None


def _from_regex(html: str) -> float | None:
    matches = re.findall(r"\$\s*([0-9]{1,4}(?:[.,][0-9]{2,3})*)", html)
    for m in matches:
        price = _parse_price(m)
        if price is not None and price > 0:
            return price
    return None


def _parse_price(text: str) -> float | None:
    if not text:
        return None
    cleaned = re.sub(r"[^\d.]", "", str(text).replace(",", ""))
    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None
