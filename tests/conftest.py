import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Pad fixtures above the _MIN_BODY threshold (2000 bytes) in both scrapers
# so they aren't mistaken for JS shells requiring playwright.
_PAD = "<!-- " + "x" * 2100 + " -->"

# ---------------------------------------------------------------------------
# HTML fixtures
# ---------------------------------------------------------------------------

PRODUCT_JSON_LD_HTML = f"""<html><head>
<script type="application/ld+json">
{{"@type": "Product", "name": "Test Product",
 "offers": {{"price": "49.99", "priceCurrency": "USD"}}}}
</script>
</head><body>{_PAD}</body></html>"""

PRODUCT_META_ITEMPROP_HTML = f"""<html><head>
<meta itemprop="price" content="29.99">
</head><body>{_PAD}</body></html>"""

PRODUCT_META_OG_HTML = f"""<html><head>
<meta property="og:price:amount" content="55.00">
</head><body>{_PAD}</body></html>"""

PRODUCT_CSS_CLASS_HTML = f"""<html><body>
<span class="price">$39.99</span>{_PAD}
</body></html>"""

PRODUCT_CSS_DATA_ATTR_HTML = f"""<html><body>
<span data-price="89.99">$89.99</span>{_PAD}
</body></html>"""

PRODUCT_REGEX_HTML = f"""<html><body>
<p>Buy now for only $79.00 today.</p>{_PAD}
</body></html>"""

PRODUCT_ARITZIA_HTML = f"""<html><body>
<span data-test="product-price">$120.00</span>{_PAD}
</body></html>"""

PRODUCT_BANANA_REPUBLIC_HTML = f"""<html><body>
<span data-testid="product-price">$198.00</span>{_PAD}
</body></html>"""

LISTING_JSON_LD_HTML = f"""<html><head>
<script type="application/ld+json">
{{"@type": "ItemList", "itemListElement": [
  {{"item": {{"name": "Blazer", "url": "/product/blazer",
            "offers": {{"price": "45.00"}}, "image": "http://img/1.jpg"}}}},
  {{"item": {{"name": "Dress",  "url": "/product/dress",
            "offers": {{"price": "30.00"}}, "image": "http://img/2.jpg"}}}}
]}}
</script>
</head><body>{_PAD}</body></html>"""

LISTING_JSON_LD_WITH_NEW_ITEM_HTML = f"""<html><head>
<script type="application/ld+json">
{{"@type": "ItemList", "itemListElement": [
  {{"item": {{"name": "Blazer", "url": "/product/blazer",
            "offers": {{"price": "45.00"}}, "image": "http://img/1.jpg"}}}},
  {{"item": {{"name": "Dress",  "url": "/product/dress",
            "offers": {{"price": "30.00"}}, "image": "http://img/2.jpg"}}}},
  {{"item": {{"name": "Jacket", "url": "/product/jacket",
            "offers": {{"price": "60.00"}}, "image": "http://img/3.jpg"}}}}
]}}
</script>
</head><body>{_PAD}</body></html>"""

LISTING_ZARA_HTML = f"""<html><body>
<ul>
  <li class="product-grid-product">
    <a class="product-grid-product__figure-link" href="/product/blazer">
      <img src="http://img/1.jpg">
    </a>
    <div class="product-grid-product-info__name">Linen Blazer</div>
    <span class="money-amount__main">45.00</span>
  </li>
  <li class="product-grid-product">
    <a class="product-grid-product__figure-link" href="/product/dress">
      <img src="http://img/2.jpg">
    </a>
    <div class="product-grid-product-info__name">Floral Dress</div>
    <span class="money-amount__main">30.00</span>
  </li>
</ul>
{_PAD}
</body></html>"""

LISTING_HEURISTIC_HTML = f"""<html><body>
<article class="product-card">
  <a href="/product/abc" title="Blue Shirt">Blue Shirt</a>
  <img src="http://img/shirt.jpg">
  <span>$25.99</span>
</article>
<article class="product-card">
  <a href="/product/def" title="Red Dress">Red Dress</a>
  <img src="http://img/dress.jpg">
  <span>$45.00</span>
</article>
{_PAD}
</body></html>"""

JS_SHELL_HTML = "<html><body></body></html>"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_mock_response(html: str, status: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status
    resp.text = html
    resp.content = html.encode()
    resp.raise_for_status = MagicMock()
    return resp


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def storage_files(tmp_path, monkeypatch):
    """Redirect storage module file paths to isolated tmp_path files."""
    import tracker.storage as storage
    monkeypatch.setattr(storage, "PRICES_FILE", tmp_path / "prices.json")
    monkeypatch.setattr(storage, "SEEN_FILE",   tmp_path / "seen_items.json")
    return tmp_path


@pytest.fixture
def mock_smtp():
    """Patch smtplib.SMTP_SSL and yield the mock server instance."""
    with patch("smtplib.SMTP_SSL") as MockSMTP:
        yield MockSMTP.return_value.__enter__.return_value


@pytest.fixture
def smtp_env(monkeypatch):
    """Provide required Gmail env vars."""
    monkeypatch.setenv("GMAIL_USER", "sender@gmail.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "test-app-password")
