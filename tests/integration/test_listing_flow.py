"""
Integration tests for sale_finder and new_arrivals flows:
scrape listing → diff against last-run snapshot → notify → replace state.
"""
import json
import pytest
from pathlib import Path
from unittest.mock import patch

from tracker import storage
from tests.conftest import (
    LISTING_JSON_LD_HTML,
    LISTING_JSON_LD_WITH_NEW_ITEM_HTML,
    JS_SHELL_HTML,
    make_mock_response,
)

PAGE_URL = "https://example.com/sale"
# IDs extracted from LISTING_JSON_LD_HTML
BLAZER_ID = "/product/blazer"
DRESS_ID   = "/product/dress"
JACKET_ID  = "/product/jacket"  # only in LISTING_JSON_LD_WITH_NEW_ITEM_HTML


def _make_watchlist(tracker_type: str, tmp_path: Path) -> Path:
    wl = [{"type": tracker_type, "name": "Test Listing",
           "url": PAGE_URL, "email": "test@example.com"}]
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


@pytest.fixture(params=["sale_finder", "new_arrivals"])
def watchlist(request, tmp_path):
    """Parametrized: runs each test for both sale_finder and new_arrivals."""
    return _make_watchlist(request.param, tmp_path)


class TestFirstRun:
    def test_all_items_are_new_on_first_run(self, storage_files, watchlist, smtp_env, mock_smtp):
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(LISTING_JSON_LD_HTML)
            run_main(watchlist)
        assert mock_smtp.sendmail.called

    def test_first_run_stores_seen_items(self, storage_files, watchlist, smtp_env, mock_smtp):
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(LISTING_JSON_LD_HTML)
            run_main(watchlist)
        seen = storage.get_last_seen(PAGE_URL)
        assert BLAZER_ID in seen
        assert DRESS_ID  in seen


class TestSubsequentRuns:
    def test_no_email_when_nothing_new(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_seen(PAGE_URL, [BLAZER_ID, DRESS_ID])
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(LISTING_JSON_LD_HTML)
            run_main(watchlist)
        assert not mock_smtp.sendmail.called

    def test_email_sent_when_new_item_appears(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_seen(PAGE_URL, [BLAZER_ID, DRESS_ID])
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(LISTING_JSON_LD_WITH_NEW_ITEM_HTML)
            run_main(watchlist)
        assert mock_smtp.sendmail.called

    def test_email_only_contains_new_item(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_seen(PAGE_URL, [BLAZER_ID, DRESS_ID])
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(LISTING_JSON_LD_WITH_NEW_ITEM_HTML)
            run_main(watchlist)
        _, _, msg = mock_smtp.sendmail.call_args[0]
        assert "Jacket" in msg
        assert "Blazer" not in msg
        assert "Dress"  not in msg

    def test_state_replaced_not_merged_after_run(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_seen(PAGE_URL, ["/product/old1", "/product/old2"])
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(LISTING_JSON_LD_HTML)  # blazer + dress
            run_main(watchlist)
        seen = storage.get_last_seen(PAGE_URL)
        assert BLAZER_ID in seen
        assert DRESS_ID  in seen
        assert "/product/old1" not in seen  # replaced, not merged
        assert "/product/old2" not in seen


class TestEmptyScrapeGuard:
    def test_state_preserved_when_scrape_returns_empty(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_seen(PAGE_URL, [BLAZER_ID, DRESS_ID])
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(JS_SHELL_HTML)
            with patch("tracker.listing_scraper._scrape_with_playwright", return_value=[]):
                run_main(watchlist)
        seen = storage.get_last_seen(PAGE_URL)
        assert BLAZER_ID in seen
        assert DRESS_ID  in seen

    def test_no_email_when_scrape_returns_empty(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_seen(PAGE_URL, [BLAZER_ID, DRESS_ID])
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(JS_SHELL_HTML)
            with patch("tracker.listing_scraper._scrape_with_playwright", return_value=[]):
                run_main(watchlist)
        assert not mock_smtp.sendmail.called


class TestDryRun:
    def test_no_email_in_dry_run(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_seen(PAGE_URL, [BLAZER_ID])  # only one → jacket + dress are "new"
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(LISTING_JSON_LD_HTML)
            run_main(watchlist, dry_run=True)
        assert not mock_smtp.sendmail.called

    def test_state_unchanged_in_dry_run(self, storage_files, watchlist, smtp_env, mock_smtp):
        storage.update_seen(PAGE_URL, [BLAZER_ID])
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(LISTING_JSON_LD_HTML)
            run_main(watchlist, dry_run=True)
        seen = storage.get_last_seen(PAGE_URL)
        assert seen == {BLAZER_ID}  # not updated
        assert DRESS_ID not in seen


class TestRenotificationBehavior:
    def test_item_that_returns_after_leaving_triggers_alert(self, storage_files, watchlist, smtp_env, mock_smtp):
        # Blazer was seen, disappeared, and is back — should alert (replace-on-write semantics)
        storage.update_seen(PAGE_URL, ["/product/other"])  # last run had only "other"
        with patch("requests.get") as mock_get:
            mock_get.return_value = make_mock_response(LISTING_JSON_LD_HTML)  # blazer + dress back
            run_main(watchlist)
        assert mock_smtp.sendmail.called
        _, _, msg = mock_smtp.sendmail.call_args[0]
        assert "Blazer" in msg
