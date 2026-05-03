"""Unit tests for tracker/scraper.py — price extraction strategies."""
import pytest
from unittest.mock import patch, MagicMock
from bs4 import BeautifulSoup

from tracker.scraper import (
    _parse_price,
    _from_json_ld,
    _from_meta,
    _from_css,
    _from_regex,
    _from_site_selectors,
    fetch_price,
)
from tests.conftest import (
    PRODUCT_JSON_LD_HTML,
    PRODUCT_META_ITEMPROP_HTML,
    PRODUCT_META_OG_HTML,
    PRODUCT_CSS_CLASS_HTML,
    PRODUCT_CSS_DATA_ATTR_HTML,
    PRODUCT_REGEX_HTML,
    PRODUCT_ARITZIA_HTML,
    PRODUCT_BANANA_REPUBLIC_HTML,
    JS_SHELL_HTML,
    make_mock_response,
)


class TestParsePrice:
    def test_plain_decimal(self):
        assert _parse_price("49.99") == 49.99

    def test_strips_dollar_sign(self):
        assert _parse_price("$49.99") == 49.99

    def test_strips_comma_thousands(self):
        assert _parse_price("1,299.99") == 1299.99

    def test_empty_string_returns_none(self):
        assert _parse_price("") is None

    def test_none_returns_none(self):
        assert _parse_price(None) is None

    def test_non_numeric_returns_none(self):
        assert _parse_price("free") is None

    def test_zero_is_valid(self):
        assert _parse_price("0.00") == 0.0


class TestFromJsonLd:
    def test_extracts_offers_price(self):
        soup = BeautifulSoup(PRODUCT_JSON_LD_HTML, "lxml")
        assert _from_json_ld(soup) == 49.99

    def test_handles_list_of_schemas(self):
        html = """<html><head><script type="application/ld+json">
        [{"@type": "BreadcrumbList"}, {"@type": "Product",
         "offers": {"price": "99.00"}}]
        </script></head><body></body></html>"""
        soup = BeautifulSoup(html, "lxml")
        assert _from_json_ld(soup) == 99.00

    def test_handles_list_offers(self):
        html = """<html><head><script type="application/ld+json">
        {"@type": "Product", "offers": [{"price": "75.00"}, {"price": "80.00"}]}
        </script></head><body></body></html>"""
        soup = BeautifulSoup(html, "lxml")
        assert _from_json_ld(soup) == 75.00

    def test_returns_none_when_no_offers(self):
        html = '<html><head><script type="application/ld+json">{"@type": "WebPage"}</script></head></html>'
        soup = BeautifulSoup(html, "lxml")
        assert _from_json_ld(soup) is None

    def test_returns_none_when_no_script(self):
        soup = BeautifulSoup("<html><body></body></html>", "lxml")
        assert _from_json_ld(soup) is None

    def test_skips_malformed_json(self):
        html = '<html><head><script type="application/ld+json">NOT JSON</script></head></html>'
        soup = BeautifulSoup(html, "lxml")
        assert _from_json_ld(soup) is None


class TestFromMeta:
    def test_itemprop_price(self):
        soup = BeautifulSoup(PRODUCT_META_ITEMPROP_HTML, "lxml")
        assert _from_meta(soup) == 29.99

    def test_og_price_amount(self):
        soup = BeautifulSoup(PRODUCT_META_OG_HTML, "lxml")
        assert _from_meta(soup) == 55.00

    def test_returns_none_when_no_meta(self):
        soup = BeautifulSoup("<html><body></body></html>", "lxml")
        assert _from_meta(soup) is None


class TestFromCss:
    def test_price_class(self):
        soup = BeautifulSoup(PRODUCT_CSS_CLASS_HTML, "lxml")
        assert _from_css(soup) == 39.99

    def test_data_price_attribute(self):
        soup = BeautifulSoup(PRODUCT_CSS_DATA_ATTR_HTML, "lxml")
        assert _from_css(soup) == 89.99

    def test_itemprop_element(self):
        html = '<html><body><span itemprop="price" content="65.00">$65.00</span></body></html>'
        soup = BeautifulSoup(html, "lxml")
        assert _from_css(soup) == 65.00

    def test_returns_none_when_no_price_element(self):
        soup = BeautifulSoup("<html><body><p>No price here</p></body></html>", "lxml")
        assert _from_css(soup) is None


class TestFromRegex:
    def test_finds_dollar_amount(self):
        assert _from_regex(PRODUCT_REGEX_HTML) == 79.00

    def test_returns_none_when_no_price(self):
        assert _from_regex("<html><body>No price here</body></html>") is None

    def test_finds_first_valid_price(self):
        html = "<html><body><p>Was $100.00, now $79.99</p></body></html>"
        assert _from_regex(html) == 100.00


class TestFromSiteSelectors:
    def test_aritzia_data_test(self):
        soup = BeautifulSoup(PRODUCT_ARITZIA_HTML, "lxml")
        assert _from_site_selectors(soup, "www.aritzia.com") == 120.00

    def test_banana_republic_data_testid(self):
        soup = BeautifulSoup(PRODUCT_BANANA_REPUBLIC_HTML, "lxml")
        assert _from_site_selectors(soup, "bananarepublic.gapcanada.ca") == 198.00

    def test_returns_none_for_unknown_site(self):
        soup = BeautifulSoup("<html><body><span>$50</span></body></html>", "lxml")
        assert _from_site_selectors(soup, "www.unknown.com") is None

    def test_returns_none_when_selector_not_found(self):
        soup = BeautifulSoup("<html><body><p>No price</p></body></html>", "lxml")
        assert _from_site_selectors(soup, "www.aritzia.com") is None


class TestFetchPrice:
    def test_extracts_price_via_json_ld(self):
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(PRODUCT_JSON_LD_HTML)
            assert fetch_price("https://example.com/product") == 49.99

    def test_returns_none_on_network_error(self):
        with patch("requests.get") as mock_get:
            mock_get.side_effect = ConnectionError("timeout")
            assert fetch_price("https://example.com/product") is None

    def test_falls_back_to_playwright_on_js_shell(self):
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(JS_SHELL_HTML)
            with patch("tracker.scraper._fetch_with_playwright") as mock_pw:
                mock_pw.return_value = 55.00
                price = fetch_price("https://example.com/product")
        mock_pw.assert_called_once()
        assert price == 55.00

    def test_returns_none_when_both_tiers_fail(self):
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(JS_SHELL_HTML)
            with patch("tracker.scraper._fetch_with_playwright", return_value=None):
                assert fetch_price("https://example.com/product") is None

    def test_skips_playwright_when_requests_succeeds(self):
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(PRODUCT_JSON_LD_HTML)
            with patch("tracker.scraper._fetch_with_playwright") as mock_pw:
                fetch_price("https://example.com/product")
        mock_pw.assert_not_called()
