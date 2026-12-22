# COD Order Verification Agent

A SaaS tool for online sellers in Pakistan. It collects orders from Shopify, WooCommerce and WhatsApp into one place, detects duplicates, and confirms cash-on-delivery (COD) orders before they ship.

Project decisions and learning log: see [`PROGRESS.md`](PROGRESS.md).

## Planned features

- Unified order inbox (Shopify first, WooCommerce later)
- Duplicate order detection (flag only, never auto-delete)
- WhatsApp order intake and confirmation flow
- Manual call queue (Phase A), AI voice confirmation (later phases)
- Delivery-day WhatsApp reminders
- Analytics: confirmation rate, return rate, results by ad source

## Tech stack

Python, FastAPI, SQLAlchemy, SQLite (development).

## Getting started

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/health`. You should see `{"status":"ok"}`.

## Running tests

```bash
pytest
```

## Project structure

```
app/
  db.py              database engine and session
  main.py            FastAPI app
  models/            database tables
  services/          business logic (status machine, duplicate rules)
  routes/            API endpoints
tests/               automated tests
docs/                design notes
```

## Status

Early development. See `PROGRESS.md` for the current module.
