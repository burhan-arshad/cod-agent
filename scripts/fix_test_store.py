"""Reset a LOCAL test store so the Test lab signature matches.
python -m scripts.fix_test_store [store_id]
"""
import sys

from sqlalchemy import select

import app.models.tables  # noqa: F401
from app.db import SessionLocal
from app.models.tables import Store

DOMAIN, SECRET = "demo.myshopify.com", "s3cret"

with SessionLocal() as session:
    stores = session.scalars(select(Store).order_by(Store.id)).all()
    if not stores:
        sys.exit("No store yet. Create one on the Stores page first.")
    # The store that already owns the domain wins, because a domain must be unique.
    owner = next((s for s in stores if s.shopify_domain == DOMAIN), None)
    store = session.get(Store, int(sys.argv[1])) if len(sys.argv) > 1 else owner or stores[0]
    if store is None or (owner and owner is not store):
        sys.exit(f"Use store id {owner.id if owner else stores[0].id}")
    store.shopify_domain, store.shopify_webhook_secret = DOMAIN, SECRET
    session.commit()
    print(f"Store #{store.id} '{store.name}': domain={DOMAIN} secret={SECRET}")