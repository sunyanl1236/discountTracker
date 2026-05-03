import json
from pathlib import Path

BASE = Path(__file__).parent.parent
PRICES_FILE = BASE / "prices.json"
SEEN_FILE = BASE / "seen_items.json"


def load_prices() -> dict:
    return json.loads(PRICES_FILE.read_text()) if PRICES_FILE.exists() else {}


def save_prices(data: dict) -> None:
    PRICES_FILE.write_text(json.dumps(data, indent=2))


def load_seen() -> dict:
    return json.loads(SEEN_FILE.read_text()) if SEEN_FILE.exists() else {}


def save_seen(data: dict) -> None:
    SEEN_FILE.write_text(json.dumps(data, indent=2))


def get_last_price(url: str) -> float | None:
    prices = load_prices()
    entry = prices.get(url)
    return entry["last_price"] if entry else None


def update_price(url: str, name: str, price: float) -> None:
    prices = load_prices()
    entry = prices.get(url, {"name": name, "history": []})
    entry.setdefault("history", [])
    entry["last_price"] = price
    entry["history"].append({"date": _today(), "price": price})
    prices[url] = entry
    save_prices(prices)


def get_last_seen(url: str) -> set[str]:
    return set(load_seen().get(url, []))


def update_seen(url: str, item_ids: list[str]) -> None:
    """Replace (not accumulate) the seen set for this URL."""
    if not item_ids:
        return
    seen = load_seen()
    seen[url] = item_ids
    save_seen(seen)


def _today() -> str:
    from datetime import date
    return date.today().isoformat()
