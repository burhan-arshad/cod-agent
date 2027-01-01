"""Owner accounts: password hashing, session tokens and which rows an owner may touch."""
import hashlib, hmac, secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models.tables import Account, ChatDraft, Message, Order, Product, Store, Variant


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def sha(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return f"{salt}${key.hex()}"


def check_password(password: str, stored: str) -> bool:
    return hmac.compare_digest(hash_password(password, stored.split("$")[0]), stored)


def start_session(session, account: Account) -> str:
    token = secrets.token_urlsafe(32)
    account.session_hash, account.session_expires = sha(token), now() + timedelta(days=7)
    session.commit()
    return token


def account_for(session, token: str) -> Account | None:
    account = session.scalar(select(Account).where(Account.session_hash == sha(token)))
    return account if account and account.session_expires > now() else None


def _store_of(session, name: str, value: int) -> int | None:
    if name == "store_id":
        return value
    if name == "variant_id":
        variant = session.get(Variant, value)
        return session.get(Product, variant.product_id).store_id if variant else None
    model = {"order_id": Order, "message_id": Message, "draft_id": ChatDraft}.get(name)
    row = session.get(model, value) if model else None
    return row.store_id if row else None


def owns(session, account: Account, params: dict) -> bool:
    """Unknown parameters are refused, so a new route is closed until it is added here."""
    for name, value in params.items():
        store_id = _store_of(session, name, int(value)) if str(value).isdigit() else None
        store = session.get(Store, store_id) if store_id is not None else None
        if store is None or store.owner_id != account.id:
            return False
    return True
