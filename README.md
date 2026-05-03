# discountTracker

A zero-cost price and sale tracker for clothing and retail websites. Runs daily via GitHub Actions, scrapes product and listing pages, and sends Gmail email alerts when prices drop or new sale/arrival items appear.

## Features

- **Price Drop Alerts** — track a specific product URL and get notified when the price falls
- **Sale Finder** — monitor a sale/category page and get a digest of newly listed sale items
- **New Arrivals** — monitor a new-in page and get a digest of newly added products
- **Smart scraping** — multi-strategy extraction (JSON-LD → meta tags → CSS → regex), with automatic Playwright fallback for JavaScript-heavy SPAs
- **Zero cost** — runs on GitHub Actions free tier, sends via Gmail SMTP, stores state in the repo

## How It Looks

**Price drop email**
```
Subject: Price Drop: Aritzia Define Skort

Aritzia Define Skort dropped in price!

Was:    $160.00
Now:    $110.00
Saved:  $50.00 (31% off)

View product: https://www.aritzia.com/...
```

**Sale / New Arrivals digest**
```
Subject: 36 New Sale Items — H&M Women Sale (2026-05-02)

┌─────────────────┬─────────────────┬─────────────────┐
│   [thumbnail]   │   [thumbnail]   │   [thumbnail]   │
│ Linen Blazer    │ Floral Dress    │ Knit Cardigan   │
│   $45.00        │   $29.99        │   $35.00        │
│  [View Item →]  │  [View Item →]  │  [View Item →]  │
└─────────────────┴─────────────────┴─────────────────┘
```

## Quick Start

### 1. Clone and install

```bash
git clone https://github.com/your-username/discountTracker.git
cd discountTracker
pip install -r requirements.txt
playwright install chromium   # only needed for JS-heavy sites
```

### 2. Configure Gmail

You need a **Google App Password** (not your regular Gmail password):

1. Go to [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)
2. Enable 2-Step Verification if not already on
3. Create an app password → name it "discountTracker" → copy the 16-char code

Create a `.env` file in the project root:

```
GMAIL_USER=you@gmail.com
GMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx
```

### 3. Add things to track

Edit `watchlist.json`:

```json
[
  {
    "type": "price_drop",
    "name": "Aritzia Define Skort",
    "url": "https://www.aritzia.com/en/product/...",
    "email": "you@gmail.com"
  },
  {
    "type": "sale_finder",
    "name": "H&M Women Sale",
    "url": "https://www2.hm.com/en_us/sale/women/view-all.html",
    "email": "you@gmail.com"
  },
  {
    "type": "new_arrivals",
    "name": "Zara New In",
    "url": "https://www.zara.com/us/en/new-in-woman-mkt1198.html",
    "email": "you@gmail.com"
  }
]
```

### 4. Run

```bash
# Interactive mode — add URLs, choose dry-run or live
python -m tracker.cli

# Dry run — prints results, no emails sent, no state changes
python -m tracker.main --dry-run

# Live run
python -m tracker.main
```

## GitHub Actions Setup

The tracker runs automatically every day at 9am UTC.

### Required Secrets

Set these in your repo → **Settings → Secrets and variables → Actions**:

| Secret | Description |
|--------|-------------|
| `GMAIL_USER` | Gmail address to send from |
| `GMAIL_APP_PASSWORD` | 16-char Google App Password |
| `GH_PAT` | Personal Access Token with `repo` scope — used to commit updated state files back to the repo |

To create a PAT: GitHub → your avatar → **Settings → Developer settings → Personal access tokens → Tokens (classic)** → generate with `repo` scope.

### Manual trigger

Go to **Actions → Daily Price & Sale Check → Run workflow** to trigger a run without waiting for the daily schedule.

## Tracker Types

| Type | What it watches | When it emails |
|------|----------------|----------------|
| `price_drop` | A single product page | Current price < last recorded price |
| `sale_finder` | A sale/category listing page | New items appear on the page since last run |
| `new_arrivals` | A new-arrivals listing page | New items appear on the page since last run |

## Supported Sites (best results)

Sites with site-specific CSS selectors built in:

| Site | Type | Notes |
|------|------|-------|
| Zara | listing | Playwright required (React SPA) |
| H&M | listing | JSON-LD works via requests |
| ASOS | listing | Playwright required |
| Aritzia | price_drop | Works via requests |
| Banana Republic | price_drop | Works via requests |
| Amazon | price_drop | Best-effort; heavy anti-bot protection |
| Free People | new_arrivals | JSON-LD works via requests |

Any other site can be added — if scraping fails, add a selector entry to `SITE_SELECTORS` in `tracker/scraper.py` (price_drop) or `tracker/listing_scraper.py` (listings).

## Project Structure

```
discountTracker/
├── tracker/
│   ├── main.py              # orchestrator — reads watchlist, runs all entries
│   ├── cli.py               # interactive CLI for managing the watchlist
│   ├── scraper.py           # single-product price extractor
│   ├── listing_scraper.py   # listing page scraper (requests → Playwright fallback)
│   ├── storage.py           # load/save prices.json and seen_items.json
│   └── notifier.py          # Gmail SMTP sender
├── tests/
│   ├── unit/                # unit tests for each module
│   └── integration/         # end-to-end flow tests
├── .github/workflows/
│   └── check_prices.yml     # daily GitHub Actions cron
├── watchlist.json           # your tracked items (edit this)
├── prices.json              # price history — auto-updated by CI
├── seen_items.json          # last-run item snapshots — auto-updated by CI
├── docs/design.md           # full system design documentation
└── requirements.txt
```

## Running Tests

```bash
pip install pytest
python -m pytest tests/ -v
```

126 tests covering unit behaviour and end-to-end flows for all three tracker types.

## Known Limitations

- **Amazon** — heavy anti-bot protection; price extraction may silently fail
- **JS-heavy SPAs** (Zara, ASOS) — require Playwright (`playwright install chromium`); some sites use fingerprinting that may detect headless browsers
- **Pagination** — only the first page of a listing is scraped (~20–60 items)
- **GitHub Actions free tier** — 2000 minutes/month; the daily run uses ~3–5 minutes
