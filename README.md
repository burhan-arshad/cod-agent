# COD Order Verification Agent

Shopify/WooCommerce aur WhatsApp ke orders ek jagah, COD confirmation, duplicate detection.
Progress aur faislay: `PROGRESS.md`.

## Setup
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```
Browser mein `http://127.0.0.1:8000/health` kholo, `{"status":"ok"}` aana chahiye.

## Tests
```bash
pytest
```

## Folders
- `app/models/`: database tables (Module 1, tum likhoge)
- `app/services/`: business logic (status machine, duplicate rules)
- `app/routes/`: API endpoints
- `tests/`: tests
- `docs/`: design notes
