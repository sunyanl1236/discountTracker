"""Unit tests for tracker/listing_scraper.py — listing page extraction."""
import pytest
from unittest.mock import patch, MagicMock

from tracker.listing_scraper import (
    _normalize_id,
    _parse_html,
    _from_json_ld,
    _from_site_selectors,
    _from_heuristics,
    scrape_listing,
    SITE_SELECTORS,
)
from bs4 import BeautifulSoup
from tests.conftest import (
    LISTING_JSON_LD_HTML,
    LISTING_ZARA_HTML,
    LISTING_HEURISTIC_HTML,
    JS_SHELL_HTML,
    make_mock_response,
)


class TestNormalizeId:
    def test_strips_trailing_slash(self):
        assert _normalize_id("https://example.com/product/1/") == "/product/1"

    def test_keeps_path(self):
        assert _normalize_id("https://example.com/product/abc") == "/product/abc"

    def test_drops_query_string(self):
        assert _normalize_id("https://example.com/product/1?color=red&size=M") == "/product/1"

    def test_drops_fragment(self):
        assert _normalize_id("https://example.com/product/1#details") == "/product/1"

    def test_relative_path(self):
        assert _normalize_id("/product/blazer") == "/product/blazer"


class TestFromJsonLd:
    def test_extracts_item_list(self):
        soup = BeautifulSoup(LISTING_JSON_LD_HTML, "lxml")
        items = _from_json_ld(soup, "https://example.com/sale")
        assert len(items) == 2
        assert items[0]["name"] == "Blazer"
        assert items[0]["price"] == 45.00
        assert items[1]["name"] == "Dress"
        assert items[1]["price"] == 30.00

    def test_item_urls_are_absolute(self):
        soup = BeautifulSoup(LISTING_JSON_LD_HTML, "lxml")
        items = _from_json_ld(soup, "https://example.com/sale")
        assert items[0]["url"].startswith("https://example.com")

    def test_item_ids_are_normalized_paths(self):
        soup = BeautifulSoup(LISTING_JSON_LD_HTML, "lxml")
        items = _from_json_ld(soup, "https://example.com/sale")
        assert items[0]["id"] == "/product/blazer"

    def test_returns_empty_for_non_itemlist_schema(self):
        html = """<html><head><script type="application/ld+json">
        {"@type": "Product", "name": "Single product"}
        </script></head><body></body></html>"""
        soup = BeautifulSoup(html, "lxml")
        assert _from_json_ld(soup, "https://example.com") == []

    def test_returns_empty_when_no_script(self):
        soup = BeautifulSoup("<html><body></body></html>", "lxml")
        assert _from_json_ld(soup, "https://example.com") == []


class TestFromSiteSelectors:
    def test_zara_extracts_cards(self):
        soup = BeautifulSoup(LISTING_ZARA_HTML, "lxml")
        items = _from_site_selectors(soup, "https://www.zara.com/sale", SITE_SELECTORS["www.zara.com"])
        assert len(items) == 2
        assert items[0]["name"] == "Linen Blazer"
        assert items[0]["price"] == 45.00
        assert items[1]["name"] == "Floral Dress"

    def test_zara_image_url(self):
        soup = BeautifulSoup(LISTING_ZARA_HTML, "lxml")
        items = _from_site_selectors(soup, "https://www.zara.com/sale", SITE_SELECTORS["www.zara.com"])
        assert items[0]["image_url"] == "http://img/1.jpg"

    def test_returns_empty_when_no_cards_found(self):
        soup = BeautifulSoup("<html><body><p>No products</p></body></html>", "lxml")
        items = _from_site_selectors(soup, "https://www.zara.com/sale", SITE_SELECTORS["www.zara.com"])
        assert items == []


class TestFromHeuristics:
    def test_finds_article_product_cards(self):
        soup = BeautifulSoup(LISTING_HEURISTIC_HTML, "lxml")
        items = _from_heuristics(soup, "https://www.somesite.com/sale")
        assert len(items) == 2

    def test_extracts_product_urls(self):
        soup = BeautifulSoup(LISTING_HEURISTIC_HTML, "lxml")
        items = _from_heuristics(soup, "https://www.somesite.com/sale")
        urls = [i["url"] for i in items]
        assert any("/product/abc" in u for u in urls)
        assert any("/product/def" in u for u in urls)

    def test_skips_cards_without_price(self):
        html = """<html><body>
        <article class="product-card">
          <a href="/product/free">Free Item</a>
        </article>
        </body></html>"""
        soup = BeautifulSoup(html, "lxml")
        items = _from_heuristics(soup, "https://example.com")
        assert items == []

    def test_returns_empty_for_page_with_no_cards(self):
        soup = BeautifulSoup("<html><body><p>No products</p></body></html>", "lxml")
        assert _from_heuristics(soup, "https://example.com") == []


class TestParseHtml:
    def test_json_ld_takes_priority(self):
        # Page has both JSON-LD and heuristic cards — JSON-LD should win
        items = _parse_html("https://example.com/sale", LISTING_JSON_LD_HTML)
        assert len(items) == 2
        assert items[0]["name"] == "Blazer"

    def test_falls_back_to_site_selectors(self):
        items = _parse_html("https://www.zara.com/sale", LISTING_ZARA_HTML)
        assert len(items) == 2

    def test_falls_back_to_heuristics(self):
        items = _parse_html("https://www.somesite.com/sale", LISTING_HEURISTIC_HTML)
        assert len(items) == 2

    def test_empty_page_returns_empty(self):
        assert _parse_html("https://example.com", "<html><body></body></html>") == []


class TestScrapeListing:
    def test_returns_items_on_successful_request(self):
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(LISTING_JSON_LD_HTML)
            items = scrape_listing("https://example.com/sale")
        assert len(items) == 2

    def test_triggers_playwright_on_js_shell(self):
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(JS_SHELL_HTML)
            with patch("tracker.listing_scraper._scrape_with_playwright") as mock_pw:
                mock_pw.return_value = [{"id": "/p/1", "name": "A", "url": "/p/1", "price": 10.0, "image_url": ""}]
                items = scrape_listing("https://example.com/sale")
        mock_pw.assert_called_once()
        assert len(items) == 1

    def test_returns_empty_on_network_error(self):
        with patch("requests.get") as mock_get:
            mock_get.side_effect = ConnectionError("network down")
            items = scrape_listing("https://example.com/sale")
        assert items == []

    def test_skips_playwright_when_requests_succeeds(self):
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(LISTING_JSON_LD_HTML)
            with patch("tracker.listing_scraper._scrape_with_playwright") as mock_pw:
                scrape_listing("https://example.com/sale")
        mock_pw.assert_not_called()
