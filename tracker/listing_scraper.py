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

# Site-specific CSS overrides: {hostname: {card, name, price, link, image}}
SITE_SELECTORS = {
    "www.zara.com": {
        "card": "li.product-grid-product",
        "name": ".product-grid-product-info__name",
        "price": ".money-amount__main",
        "link": "a.product-grid-product__figure-link",
        "image": "img",
    },
    "www.hm.com": {
        "card": "article.product-item",
        "name": ".item-heading",
        "price": ".price",
        "link": "a",
        "image": "img",
    },
    "www.asos.com": {
        "card": "article[data-auto-id='productTile']",
        "name": "[data-auto-id='productTileDescription']",
        "price": "[data-auto-id='productTilePrice']",
        "link": "a[data-auto-id='productTileLink']",
        "image": "img",
    },
}

_MIN_BODY = 2000  # bytes below which we assume JS rendering is needed


def scrape_listing(url: str) -> list[dict]:
    """
    Return list of {id, name, url, price, image_url} for all products on a listing page.
    Tries requests first; falls back to playwright for JS-heavy pages.
    """
    items = _scrape_with_requests(url)
    if items:
        return items
    print("  [listing] requests returned no items, trying playwright...")
    return _scrape_with_playwright(url)


def _scrape_with_requests(url: str) -> list[dict]:
    try:
        resp = requests.get(url, headers=_headers(), timeout=20)
        resp.raise_for_status()
    except Exception as e:
        print(f"  [listing] fetch failed: {e}")
        return []

    if len(resp.content) < _MIN_BODY:
        return []

    return _parse_html(url, resp.text)


def _scrape_with_playwright(url: str) -> list[dict]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("  [listing] playwright not installed; skipping JS fallback")
        return []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(user_agent=_headers()["User-Agent"])
            page.goto(url, wait_until="networkidle", timeout=30000)
            html = page.content()
            browser.close()
        return _parse_html(url, html)
    except Exception as e:
        print(f"  [listing] playwright failed: {e}")
        return []


def _parse_html(base_url: str, html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    hostname = urllib.parse.urlparse(base_url).hostname or ""

    items = _from_json_ld(soup, base_url)
    if items:
        return items

    selectors = SITE_SELECTORS.get(hostname)
    if selectors:
        items = _from_site_selectors(soup, base_url, selectors)
        if items:
            return items

    return _from_heuristics(soup, base_url)


def _from_json_ld(soup: BeautifulSoup, base_url: str) -> list[dict]:
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
            if isinstance(data, list):
                data = next((d for d in data if d.get("@type") in ("ItemList", "ProductCollection")), None)
            if not data or data.get("@type") not in ("ItemList", "ProductCollection"):
                continue
            items = []
            for element in data.get("itemListElement", []):
                item = element.get("item", element)
                product_url = item.get("url", "")
                items.append({
                    "id": _normalize_id(product_url or item.get("@id", "")),
                    "name": item.get("name", ""),
                    "url": _abs(product_url, base_url),
                    "price": _extract_offer_price(item),
                    "image_url": _first_image(item),
                })
            if items:
                return items
        except Exception:
            continue
    return []


def _from_site_selectors(soup: BeautifulSoup, base_url: str, sel: dict) -> list[dict]:
    items = []
    for card in soup.select(sel["card"]):
        link_tag = card.select_one(sel["link"])
        href = link_tag.get("href", "") if link_tag else ""
        product_url = _abs(href, base_url)
        name_tag = card.select_one(sel["name"])
        price_tag = card.select_one(sel["price"])
        img_tag = card.select_one(sel["image"])
        items.append({
            "id": _normalize_id(product_url),
            "name": name_tag.get_text(strip=True) if name_tag else "",
            "url": product_url,
            "price": _parse_price(price_tag.get_text() if price_tag else ""),
            "image_url": img_tag.get("src") or img_tag.get("data-src", "") if img_tag else "",
        })
    return items


def _from_heuristics(soup: BeautifulSoup, base_url: str) -> list[dict]:
    """Generic fallback: find <article> or <li> tags that look like product cards."""
    items = []
    price_re = re.compile(r"\$\s*\d+")
    candidates = soup.find_all(["article", "li"], class_=re.compile(r"product|item|card", re.I))

    for card in candidates:
        link_tag = card.find("a", href=True)
        if not link_tag:
            continue
        href = _abs(link_tag["href"], base_url)
        text = card.get_text(" ", strip=True)
        if not price_re.search(text):
            continue
        img_tag = card.find("img")
        price_match = price_re.search(text)
        items.append({
            "id": _normalize_id(href),
            "name": (link_tag.get("title") or link_tag.get_text(strip=True))[:120],
            "url": href,
            "price": _parse_price(price_match.group() if price_match else ""),
            "image_url": img_tag.get("src") or img_tag.get("data-src", "") if img_tag else "",
        })
    return items


def _abs(href: str, base: str) -> str:
    return urllib.parse.urljoin(base, href)


def _normalize_id(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    return parsed.path.rstrip("/")


def _extract_offer_price(item: dict) -> float | None:
    offers = item.get("offers")
    if isinstance(offers, list):
        offers = offers[0]
    if isinstance(offers, dict):
        return _parse_price(str(offers.get("price", "")))
    return None


def _first_image(item: dict) -> str:
    img = item.get("image")
    if isinstance(img, list):
        img = img[0]
    if isinstance(img, dict):
        return img.get("url", "")
    return img or ""


def _parse_price(text: str) -> float | None:
    if not text:
        return None
    cleaned = re.sub(r"[^\d.]", "", str(text).replace(",", ""))
    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None
