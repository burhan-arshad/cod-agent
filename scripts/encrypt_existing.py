"""Encrypt secrets saved before encryption existed, or re-encrypt everything after a key rotation.

Run:  python -m scripts.encrypt_existing
Rotation: put the NEW key first in SECRETS_ENCRYPTION_KEY (new,old), run this, then drop the old key.
"""
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models.tables import Store
from app.services.secrets_box import check_ready, is_encrypted

FIELDS = ("shopify_webhook_secret", "whatsapp_access_token")


def encrypt_all(session: Session) -> dict:
    """Rewrite every stored secret with the current first key."""
    raw = session.execute(text("select shopify_webhook_secret, whatsapp_access_token from stores")).all()
    plaintext = sum(1 for row in raw for value in row if value is not None and not is_encrypted(value))

    rewritten = 0
    for store in session.scalars(select(Store)):
        for field in FIELDS:
            if getattr(store, field) is not None:
                flag_modified(store, field)  # same value, but force an UPDATE so it is re-encrypted
                rewritten += 1
    session.commit()
    return {"rewritten": rewritten, "were_plaintext": plaintext}


if __name__ == "__main__":
    from app.db import SessionLocal

    check_ready()
    with SessionLocal() as db:
        print(encrypt_all(db))