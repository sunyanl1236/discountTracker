"""Unit tests for tracker/notifier.py — email formatting and sending."""
import pytest
from tracker.notifier import send_price_drop, send_digest


@pytest.fixture(autouse=True)
def gmail_env(smtp_env):
    """Ensure Gmail env vars are set for every test in this module."""


class TestSendPriceDrop:
    def test_sends_via_smtp(self, mock_smtp):
        send_price_drop("to@example.com", "Headphones", "https://example.com/p", 100.0, 80.0)
        assert mock_smtp.sendmail.called

    def test_sends_to_correct_recipient(self, mock_smtp):
        send_price_drop("recipient@example.com", "Product", "https://example.com/p", 100.0, 80.0)
        _, to, _ = mock_smtp.sendmail.call_args[0]
        assert to == "recipient@example.com"

    def test_subject_contains_product_name(self, mock_smtp):
        send_price_drop("to@example.com", "Sony Headphones", "https://example.com/p", 350.0, 280.0)
        _, _, msg = mock_smtp.sendmail.call_args[0]
        assert "Sony Headphones" in msg

    def test_email_body_contains_old_price(self, mock_smtp):
        send_price_drop("to@example.com", "Product", "https://example.com/p", 100.0, 75.0)
        _, _, msg = mock_smtp.sendmail.call_args[0]
        assert "100.00" in msg

    def test_email_body_contains_new_price(self, mock_smtp):
        send_price_drop("to@example.com", "Product", "https://example.com/p", 100.0, 75.0)
        _, _, msg = mock_smtp.sendmail.call_args[0]
        assert "75.00" in msg

    def test_email_body_contains_product_url(self, mock_smtp):
        send_price_drop("to@example.com", "Product", "https://example.com/p/123", 100.0, 75.0)
        _, _, msg = mock_smtp.sendmail.call_args[0]
        assert "https://example.com/p/123" in msg

    def test_logs_in_before_sending(self, mock_smtp):
        send_price_drop("to@example.com", "Product", "https://example.com/p", 100.0, 80.0)
        mock_smtp.login.assert_called_once_with("sender@gmail.com", "test-app-password")


class TestSendDigest:
    ITEMS = [
        {"id": "/p/1", "name": "Linen Blazer", "url": "https://zara.com/p/1",  "price": 45.0, "image_url": "http://img/1.jpg"},
        {"id": "/p/2", "name": "Floral Dress",  "url": "https://zara.com/p/2", "price": 30.0, "image_url": ""},
    ]

    def test_sends_via_smtp(self, mock_smtp):
        send_digest("to@example.com", "Zara Sale", "sale_finder", self.ITEMS)
        assert mock_smtp.sendmail.called

    def test_sends_to_correct_recipient(self, mock_smtp):
        send_digest("to@example.com", "Zara Sale", "sale_finder", self.ITEMS)
        _, to, _ = mock_smtp.sendmail.call_args[0]
        assert to == "to@example.com"

    def test_subject_contains_tracker_name(self, mock_smtp):
        send_digest("to@example.com", "Zara Sale", "sale_finder", self.ITEMS)
        _, _, msg = mock_smtp.sendmail.call_args[0]
        assert "Zara Sale" in msg

    def test_subject_contains_item_count(self, mock_smtp):
        send_digest("to@example.com", "Zara Sale", "sale_finder", self.ITEMS)
        _, _, msg = mock_smtp.sendmail.call_args[0]
        assert "2" in msg

    def test_sale_finder_label_in_subject(self, mock_smtp):
        send_digest("to@example.com", "Sale", "sale_finder", self.ITEMS)
        _, _, msg = mock_smtp.sendmail.call_args[0]
        assert "Sale" in msg

    def test_new_arrivals_label_in_subject(self, mock_smtp):
        send_digest("to@example.com", "New In", "new_arrivals", self.ITEMS)
        _, _, msg = mock_smtp.sendmail.call_args[0]
        assert "New Arrivals" in msg

    def test_email_contains_item_names(self, mock_smtp):
        send_digest("to@example.com", "Zara Sale", "sale_finder", self.ITEMS)
        _, _, msg = mock_smtp.sendmail.call_args[0]
        assert "Linen Blazer" in msg
        assert "Floral Dress" in msg

    def test_email_contains_item_prices(self, mock_smtp):
        send_digest("to@example.com", "Zara Sale", "sale_finder", self.ITEMS)
        _, _, msg = mock_smtp.sendmail.call_args[0]
        assert "45.00" in msg
        assert "30.00" in msg

    def test_dry_run_does_not_call_smtp(self, mock_smtp):
        send_digest("to@example.com", "Test", "sale_finder", self.ITEMS, dry_run=True)
        assert not mock_smtp.sendmail.called

    def test_empty_items_does_not_call_smtp(self, mock_smtp):
        send_digest("to@example.com", "Test", "sale_finder", [])
        assert not mock_smtp.sendmail.called

    def test_handles_item_without_image(self, mock_smtp):
        items = [{"id": "/p/1", "name": "Item", "url": "https://example.com/p/1",
                  "price": 20.0, "image_url": ""}]
        send_digest("to@example.com", "Test", "sale_finder", items)
        assert mock_smtp.sendmail.called  # should not raise

    def test_handles_item_without_price(self, mock_smtp):
        items = [{"id": "/p/1", "name": "Item", "url": "https://example.com/p/1",
                  "price": None, "image_url": ""}]
        send_digest("to@example.com", "Test", "sale_finder", items)
        assert mock_smtp.sendmail.called  # should not raise
