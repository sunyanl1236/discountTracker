"""Unit tests for tracker/storage.py — state persistence."""
import json
import pytest
from tracker import storage


class TestPriceStorage:
    def test_load_prices_returns_empty_when_file_absent(self, storage_files):
        assert storage.load_prices() == {}

    def test_save_and_reload_prices(self, storage_files):
        data = {"https://example.com/p": {"name": "X", "last_price": 10.0, "history": []}}
        storage.save_prices(data)
        assert storage.load_prices() == data

    def test_get_last_price_returns_none_for_unknown_url(self, storage_files):
        assert storage.get_last_price("https://example.com/p") is None

    def test_update_price_creates_new_entry(self, storage_files):
        storage.update_price("https://example.com/p", "Product", 49.99)
        prices = storage.load_prices()
        assert "https://example.com/p" in prices
        assert prices["https://example.com/p"]["last_price"] == 49.99

    def test_update_price_records_history(self, storage_files):
        storage.update_price("https://example.com/p", "Product", 49.99)
        history = storage.load_prices()["https://example.com/p"]["history"]
        assert len(history) == 1
        assert history[0]["price"] == 49.99

    def test_update_price_appends_history_on_repeat(self, storage_files):
        url = "https://example.com/p"
        storage.update_price(url, "Product", 49.99)
        storage.update_price(url, "Product", 39.99)
        history = storage.load_prices()[url]["history"]
        assert len(history) == 2
        assert history[-1]["price"] == 39.99

    def test_update_price_updates_last_price(self, storage_files):
        url = "https://example.com/p"
        storage.update_price(url, "Product", 49.99)
        storage.update_price(url, "Product", 39.99)
        assert storage.get_last_price(url) == 39.99

    def test_get_last_price_after_update(self, storage_files):
        storage.update_price("https://example.com/p", "Product", 99.00)
        assert storage.get_last_price("https://example.com/p") == 99.00

    def test_multiple_urls_stored_independently(self, storage_files):
        storage.update_price("https://example.com/a", "A", 10.00)
        storage.update_price("https://example.com/b", "B", 20.00)
        assert storage.get_last_price("https://example.com/a") == 10.00
        assert storage.get_last_price("https://example.com/b") == 20.00


class TestSeenItemsStorage:
    def test_load_seen_returns_empty_when_file_absent(self, storage_files):
        assert storage.load_seen() == {}

    def test_get_last_seen_returns_empty_set_for_unknown_url(self, storage_files):
        assert storage.get_last_seen("https://example.com/sale") == set()

    def test_update_seen_stores_items(self, storage_files):
        url = "https://example.com/sale"
        storage.update_seen(url, ["/product/a", "/product/b"])
        assert storage.get_last_seen(url) == {"/product/a", "/product/b"}

    def test_update_seen_replaces_not_merges(self, storage_files):
        url = "https://example.com/sale"
        storage.update_seen(url, ["/product/old1", "/product/old2"])
        storage.update_seen(url, ["/product/new1"])
        seen = storage.get_last_seen(url)
        assert seen == {"/product/new1"}
        assert "/product/old1" not in seen
        assert "/product/old2" not in seen

    def test_update_seen_empty_list_is_a_noop(self, storage_files):
        url = "https://example.com/sale"
        storage.update_seen(url, ["/product/a"])
        storage.update_seen(url, [])  # empty scrape — should not overwrite
        assert storage.get_last_seen(url) == {"/product/a"}

    def test_multiple_urls_stored_independently(self, storage_files):
        storage.update_seen("https://example.com/sale", ["/s/1"])
        storage.update_seen("https://example.com/new",  ["/n/1", "/n/2"])
        assert storage.get_last_seen("https://example.com/sale") == {"/s/1"}
        assert storage.get_last_seen("https://example.com/new")  == {"/n/1", "/n/2"}

    def test_seen_persisted_to_disk(self, storage_files):
        url = "https://example.com/sale"
        storage.update_seen(url, ["/product/x"])
        raw = json.loads((storage_files / "seen_items.json").read_text())
        assert "/product/x" in raw[url]
