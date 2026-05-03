"""
Usage:
  python -m tracker.main              # live run (sends emails, updates state)
  python -m tracker.main --dry-run    # print results, no emails, no state changes
"""
import json
import sys
from pathlib import Path

# Load .env when running locally (no-op in CI where secrets are set as env vars)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from tracker import scraper, listing_scraper, storage, notifier

WATCHLIST = Path(__file__).parent.parent / "watchlist.json"
DRY_RUN = "--dry-run" in sys.argv


def main():
    entries = json.loads(WATCHLIST.read_text())
    print(f"Loaded {len(entries)} watchlist entries. dry_run={DRY_RUN}\n")

    for entry in entries:
        tracker_type = entry["type"]
        name = entry["name"]
        url = entry["url"]
        email = entry["email"]

        print(f"[{tracker_type}] {name}")
        print(f"  URL: {url}")

        if tracker_type == "price_drop":
            _handle_price_drop(name, url, email)
        elif tracker_type in ("sale_finder", "new_arrivals"):
            _handle_listing(tracker_type, name, url, email)
        else:
            print(f"  [warn] unknown type '{tracker_type}', skipping")

        print()


def _handle_price_drop(name: str, url: str, email: str) -> None:
    price = scraper.fetch_price(url)
    if price is None:
        print("  Could not extract price.")
        return

    print(f"  Current price: ${price:.2f}")
    last_price = storage.get_last_price(url)

    if last_price is None:
        print("  First time tracking — recording price.")
        if not DRY_RUN:
            storage.update_price(url, name, price)
        return

    print(f"  Last price: ${last_price:.2f}")
    if price < last_price:
        saved = last_price - price
        print(f"  PRICE DROP detected! Saving ${saved:.2f}")
        if not DRY_RUN:
            notifier.send_price_drop(email, name, url, last_price, price)
            storage.update_price(url, name, price)
        else:
            print(f"  [dry-run] would send price-drop email to {email}")
    else:
        print("  No drop.")
        if not DRY_RUN:
            storage.update_price(url, name, price)


def _handle_listing(tracker_type: str, name: str, url: str, email: str) -> None:
    items = listing_scraper.scrape_listing(url)
    print(f"  Scraped {len(items)} items.")

    if not items:
        print("  No items found — skipping state update.")
        return

    current_ids = [item["id"] for item in items]
    last_seen = storage.get_last_seen(url)

    new_items = [item for item in items if item["id"] not in last_seen]
    print(f"  New items: {len(new_items)}")

    if new_items:
        if not DRY_RUN:
            notifier.send_digest(email, name, tracker_type, new_items)
            storage.update_seen(url, current_ids)
        else:
            notifier.send_digest(email, name, tracker_type, new_items, dry_run=True)
    else:
        print("  Nothing new.")
        if not DRY_RUN:
            storage.update_seen(url, current_ids)


if __name__ == "__main__":
    main()
