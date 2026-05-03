"""
Integration tests for the full price_drop flow:
scrape → compare state → notify → persist.
"""
import json
import pytest
from pathlib import Path
from unittest.mock import patch

from tracker import storage
from tests.conftest import PRODUCT_JSON_LD_HTML, make_mock_response


# Price embedded in PRODUCT_JSON_LD_HTML is 49.99
CURRENT_PRICE = 49.99
HIGHER_PRICE  = 69.99
LOWER_PRICE   = 39.99


@pytest.fixture
def watchlist(tmp_path) -> Path:
    wl = [{"type": "price_drop", "name": "Test Product",
           "url": "https://example.com/product", "email": "test@example.com"}]
    path = tmp_path / "watchlist.json"
    path.write_text(json.dumps(wl))
    return path


def run_main(watchlist_path: Path, dry_run: bool = False):
    import tracker.main as m
    orig_wl, orig_dr = m.WATCHLIST, m.DRY_RUN
    m.WATCHLIST, m.DRY_RUN = watchlist_path, dry_run
    try:
        m.main()
    finally:
        m.WATCHLIST, m.DRY_RUN = orig_wl, orig_dr


class TestFirstRun:
    def test_records_price_on_first_run(self, storage_files, watchlist, smtp_env, mock_smtp):
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(PRODUCT_JSON_LD_HTML)
            run_main(watchlist)
        assert storage.get_last_price("https://example.com/product") == CURRENT_PRICE

    def test_no_email_on_first_run(self, storage_files, watchlist, smtp_env, mock_smtp):
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(PRODUCT_JSON_LD_HTML)
            run_main(watchlist)
        assert not mock_smtp.sendmail.called


class TestPriceComparison:
    def test_no_email_when_price_unchanged(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_price("https://example.com/product", "Test Product", CURRENT_PRICE)
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(PRODUCT_JSON_LD_HTML)
            run_main(watchlist)
        assert not mock_smtp.sendmail.called

    def test_no_email_when_price_rises(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_price("https://example.com/product", "Test Product", LOWER_PRICE)
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(PRODUCT_JSON_LD_HTML)  # 49.99 > 39.99
            run_main(watchlist)
        assert not mock_smtp.sendmail.called

    def test_sends_email_on_price_drop(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_price("https://example.com/product", "Test Product", HIGHER_PRICE)
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(PRODUCT_JSON_LD_HTML)  # 49.99 < 69.99
            run_main(watchlist)
        assert mock_smtp.sendmail.called

    def test_price_drop_email_contains_both_prices(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_price("https://example.com/product", "Test Product", HIGHER_PRICE)
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(PRODUCT_JSON_LD_HTML)
            run_main(watchlist)
        _, _, msg = mock_smtp.sendmail.call_args[0]
        assert f"{HIGHER_PRICE:.2f}" in msg
        assert f"{CURRENT_PRICE:.2f}" in msg

    def test_state_updated_after_price_drop(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_price("https://example.com/product", "Test Product", HIGHER_PRICE)
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(PRODUCT_JSON_LD_HTML)
            run_main(watchlist)
        assert storage.get_last_price("https://example.com/product") == CURRENT_PRICE

    def test_state_updated_even_without_price_drop(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_price("https://example.com/product", "Test Product", LOWER_PRICE)
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(PRODUCT_JSON_LD_HTML)  # higher price
            run_main(watchlist)
        assert storage.get_last_price("https://example.com/product") == CURRENT_PRICE


class TestDryRun:
    def test_no_email_in_dry_run(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_price("https://example.com/product", "Test Product", HIGHER_PRICE)
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(PRODUCT_JSON_LD_HTML)
            run_main(watchlist, dry_run=True)
        assert not mock_smtp.sendmail.called

    def test_state_unchanged_in_dry_run(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_price("https://example.com/product", "Test Product", HIGHER_PRICE)
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(PRODUCT_JSON_LD_HTML)
            run_main(watchlist, dry_run=True)
        # Price in storage should still be the seeded value
        assert storage.get_last_price("https://example.com/product") == HIGHER_PRICE


class TestScrapeFailure:
    def test_no_email_when_scrape_fails(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_price("https://example.com/product", "Test Product", HIGHER_PRICE)
        with patch("requests.get") as mock_get:
            mock_get.side_effect = ConnectionError("timeout")
            with patch("tracker.scraper._fetch_with_playwright", return_value=None):
                run_main(watchlist)
        assert not mock_smtp.sendmail.called

    def test_state_unchanged_when_scrape_fails(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_price("https://example.com/product", "Test Product", HIGHER_PRICE)
        with patch("requests.get") as mock_get:
            mock_get.side_effect = ConnectionError("timeout")
            with patch("tracker.scraper._fetch_with_playwright", return_value=None):
                run_main(watchlist)
        assert storage.get_last_price("https://example.com/product") == HIGHER_PRICE
