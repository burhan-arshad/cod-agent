import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models.tables import Product, Store, Variant
from app.services.intake import intake_shopify_order
from cryptography.fernet import Fernet

PHONE = "+923001234567"

@pytest.fixture(autouse=True)
def _security_setup(monkeypatch):
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.delenv("DEV_FAKE_WHATSAPP", raising=False)
    for name in ("NO_REPLY_HOURS", "POSTEX_ALLOW_BOOKING"):
        monkeypatch.delenv(name, raising=False)
    from app.services.rate_limit import admin_limiter, agent_limiter
    admin_limiter.reset()
    agent_limiter.reset()
    monkeypatch.setenv("ALLOW_PAID_TEMPLATES", "1")
    # Older tests were written before the 24h window: stores without templates count as "window open".
    from app.services import outbox
    monkeypatch.setattr(outbox, "window_open", lambda session, store, phone:
                        store.confirmation_template is None and store.reminder_template is None)

@pytest.fixture
def session():
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def make_store(session, name="Demo Store", domain="demo.myshopify.com", language="roman_urdu",
               country="PK", currency="PKR", variant_ids=(111, 222)):
    store = Store(
        name=name,
        business_description="an online store",
        default_country=country,
        reply_language=language,
        currency=currency,
        shopify_domain=domain,
        shopify_webhook_secret="secret",
    )
    session.add(store)
    session.flush()
    product = Product(store_id=store.id, name="Product A")
    session.add(product)
    session.flush()
    labels = ["Size 38", "Size 39"]
    for label, vid in zip(labels, variant_ids):
        session.add(Variant(product_id=product.id, label=label, stock=5, shopify_variant_id=vid))
    session.commit()
    return store


@pytest.fixture
def store(session):
    return make_store(session)


def shopify_payload(order_id=1, phone="03001234567", lines=None):
    return {
        "id": order_id,
        "phone": phone,
        "shipping_address": {"name": "Ali", "address1": "House 5", "city": "Lahore"},
        "line_items": lines
        or [
            {"variant_id": 111, "quantity": 2, "price": "2500.00"},
            {"variant_id": 222, "quantity": 1, "price": "2500.00"},
        ],
    }


@pytest.fixture
def order(session, store):
    order, _ = intake_shopify_order(
        session, store, shopify_payload(lines=[{"variant_id": 111, "quantity": 2, "price": "2500.00"}])
    )
    return order