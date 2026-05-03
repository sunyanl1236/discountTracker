"""
Interactive CLI to manage the watchlist and run the tracker.

Usage:
  python -m tracker.cli
"""
import json
import re
import sys
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

WATCHLIST = Path(__file__).parent.parent / "watchlist.json"

TYPE_LABELS = {
    "price_drop":   "Price Drop   (single product page — alert when price falls)",
    "sale_finder":  "Sale Finder  (category/sale page — alert on new sale items)",
    "new_arrivals": "New Arrivals (new-in page — alert on newly listed products)",
}


def load_watchlist() -> list:
    if WATCHLIST.exists():
        return json.loads(WATCHLIST.read_text())
    return []


def save_watchlist(entries: list) -> None:
    WATCHLIST.write_text(json.dumps(entries, indent=2))


def _guess_type(url: str) -> str:
    url_lower = url.lower()
    if any(k in url_lower for k in ("new-in", "new_in", "new-arrival", "newarrivals", "new-collection")):
        return "new_arrivals"
    if any(k in url_lower for k in ("sale", "outlet", "clearance", "promo", "discount", "offers")):
        return "sale_finder"
    return "price_drop"


def _prompt(msg: str, default: str = "") -> str:
    hint = f" [{default}]" if default else ""
    val = input(f"{msg}{hint}: ").strip()
    return val if val else default


def _choose_type(suggested: str) -> str:
    types = list(TYPE_LABELS.keys())
    print("\n  Tracker type:")
    for i, t in enumerate(types, 1):
        marker = " <-- suggested" if t == suggested else ""
        print(f"    {i}) {TYPE_LABELS[t]}{marker}")
    while True:
        raw = _prompt("  Choose [1/2/3]", str(types.index(suggested) + 1))
        if raw in ("1", "2", "3"):
            return types[int(raw) - 1]
        print("  Please enter 1, 2, or 3.")


def add_entries(entries: list) -> list:
    default_email = entries[0]["email"] if entries else ""
    print("\nAdd URLs to track. Press Enter with no URL when done.\n")

    while True:
        url = _prompt("URL").strip().rstrip("/")
        if not url:
            break
        if not url.startswith("http"):
            print("  Doesn't look like a URL — please include https://")
            continue

        suggested = _guess_type(url)
        tracker_type = _choose_type(suggested)

        default_name = re.sub(r"https?://(?:www\.)?", "", url).split("/")[0]
        name = _prompt("  Name for this entry", default_name)
        email = _prompt("  Notify email", default_email)
        if not default_email:
            default_email = email

        entry = {"type": tracker_type, "name": name, "url": url, "email": email}
        entries.append(entry)
        print(f"  Added: [{tracker_type}] {name}\n")

    return entries


def show_watchlist(entries: list) -> None:
    if not entries:
        print("  (empty)")
        return
    for i, e in enumerate(entries, 1):
        print(f"  {i}. [{e['type']:12}] {e['name']}")
        print(f"       {e['url']}")


def remove_entries(entries: list) -> list:
    show_watchlist(entries)
    raw = _prompt("\nEnter numbers to remove (comma-separated), or Enter to skip", "")
    if not raw:
        return entries
    to_remove = set()
    for token in raw.split(","):
        token = token.strip()
        if token.isdigit() and 1 <= int(token) <= len(entries):
            to_remove.add(int(token) - 1)
    return [e for i, e in enumerate(entries) if i not in to_remove]


def main():
    print("=" * 55)
    print("  discountTracker — interactive setup")
    print("=" * 55)

    entries = load_watchlist()

    print(f"\nCurrent watchlist ({len(entries)} entries):")
    show_watchlist(entries)

    print("\nOptions:")
    print("  a) Add URLs")
    print("  r) Remove entries")
    print("  q) Quit without running")
    print("  Enter) Run tracker now (no changes)")

    action = input("\nChoice: ").strip().lower()

    if action == "q":
        sys.exit(0)
    elif action == "a":
        entries = add_entries(entries)
        save_watchlist(entries)
        print(f"\nWatchlist saved. {len(entries)} entries total.")
    elif action == "r":
        entries = remove_entries(entries)
        save_watchlist(entries)
        print(f"\nWatchlist saved. {len(entries)} entries total.")

    if not entries:
        print("Nothing to track. Add some URLs first.")
        sys.exit(0)

    dry = _prompt("\nRun mode — (l)ive or (d)ry-run?", "d").lower()
    if dry.startswith("d"):
        sys.argv.append("--dry-run")

    print("\n" + "=" * 55)
    from tracker.main import main as run
    run()


if __name__ == "__main__":
    main()
