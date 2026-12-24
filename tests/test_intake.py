import base64
import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base, get_session
from app.main import app
from app.models.tables import Customer, Order, OrderItem, Product, Variant
from app.services.intake import intake_shopify_order
from app.services.shopify_security import verify_hmac


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        product = Product(name="Sandal X")
        s.add(product)
        s.flush()
        s.add_all(
            [
                Variant(product_id=product.id, size=38, colour="black", stock=5, shopify_variant_id=111),
                Variant(product_id=product.id, size=39, colour="black", stock=3, shopify_variant_id=222),
            ]
        )
        s.commit()
        yield s


def payload(order_id=5551, phone="0300-1234567", lines=None):
    return {
        "id": order_id,
        "phone": phone,
        "shipping_address": {"name": "Ali", "address1": "House 5", "city": "Gujranwala"},
        "line_items": lines
        or [
            {"variant_id": 111, "quantity": 2, "price": "2500.00"},
            {"variant_id": 222, "quantity": 1, "price": "2500.00"},
        ],
    }


def test_creates_customer_order_and_items(session):
    order, created = intake_shopify_order(session, payload())
    assert created
    assert order.shipping_address == "House 5, Gujranwala"
    total = session.scalar(
        select(func.sum(OrderItem.quantity * OrderItem.unit_price)).where(OrderItem.order_id == order.id)
    )
    assert total == 7500
    assert session.scalar(select(Customer.phone)) == "+923001234567"


def test_same_order_twice_is_saved_once(session):
    first, created1 = intake_shopify_order(session, payload())
    second, created2 = intake_shopify_order(session, payload())
    assert created1 and not created2
    assert first.id == second.id
    assert session.scalar(select(func.count(Order.id))) == 1


def test_same_phone_different_format_reuses_customer(session):
    intake_shopify_order(session, payload(order_id=1, phone="03001234567"))
    intake_shopify_order(session, payload(order_id=2, phone="+92 300 1234567"))
    assert session.scalar(select(func.count(Customer.id))) == 1


def test_same_variant_lines_are_merged(session):
    lines = [
        {"variant_id": 111, "quantity": 1, "price": "2500.00"},
        {"variant_id": 111, "quantity": 1, "price": "2500.00"},
    ]
    order, _ = intake_shopify_order(session, payload(lines=lines))
    items = session.scalars(select(OrderItem).where(OrderItem.order_id == order.id)).all()
    assert len(items) == 1 and items[0].quantity == 2


def test_unknown_variant_is_rejected(session):
    lines = [{"variant_id": 999, "quantity": 1, "price": "2500.00"}]
    with pytest.raises(ValueError):
        intake_shopify_order(session, payload(lines=lines))


def test_verify_hmac():
    body = b'{"id": 1}'
    sig = base64.b64encode(hmac.new(b"secret", body, hashlib.sha256).digest()).decode()
    assert verify_hmac(body, sig, "secret")
    assert not verify_hmac(body, sig, "wrong")
    assert not verify_hmac(b'{"id": 2}', sig, "secret")


def test_webhook_requires_valid_signature(session, monkeypatch):
    monkeypatch.setenv("SHOPIFY_WEBHOOK_SECRET", "secret")
    app.dependency_overrides[get_session] = lambda: session
    client = TestClient(app)
    body = json.dumps(payload()).encode()

    bad = client.post("/webhooks/shopify/orders", content=body, headers={"X-Shopify-Hmac-Sha256": "nope"})
    assert bad.status_code == 401

    sig = base64.b64encode(hmac.new(b"secret", body, hashlib.sha256).digest()).decode()
    good = client.post("/webhooks/shopify/orders", content=body, headers={"X-Shopify-Hmac-Sha256": sig})
    assert good.status_code == 200 and good.json()["created"] is True
    app.dependency_overrides.clear()