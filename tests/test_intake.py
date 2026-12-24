import base64
import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import get_session
from app.main import app
from app.models.tables import Customer, Order, OrderItem
from app.services.intake import intake_shopify_order
from app.services.shopify_security import verify_hmac
from tests.conftest import make_store, shopify_payload


def test_creates_customer_order_and_items(session, store):
    order, created = intake_shopify_order(session, store, shopify_payload())
    assert created and order.store_id == store.id
    assert order.shipping_address == "House 5, Lahore"
    total = session.scalar(
        select(func.sum(OrderItem.quantity * OrderItem.unit_price)).where(OrderItem.order_id == order.id)
    )
    assert total == 7500
    assert session.scalar(select(Customer.phone)) == "+923001234567"


def test_same_order_twice_is_saved_once(session, store):
    first, c1 = intake_shopify_order(session, store, shopify_payload())
    second, c2 = intake_shopify_order(session, store, shopify_payload())
    assert c1 and not c2 and first.id == second.id
    assert session.scalar(select(func.count(Order.id))) == 1


def test_same_phone_different_format_reuses_customer(session, store):
    intake_shopify_order(session, store, shopify_payload(order_id=1, phone="03001234567"))
    intake_shopify_order(session, store, shopify_payload(order_id=2, phone="+92 300 1234567"))
    assert session.scalar(select(func.count(Customer.id))) == 1


def test_same_variant_lines_are_merged(session, store):
    lines = [
        {"variant_id": 111, "quantity": 1, "price": "2500.00"},
        {"variant_id": 111, "quantity": 1, "price": "2500.00"},
    ]
    order, _ = intake_shopify_order(session, store, shopify_payload(lines=lines))
    items = session.scalars(select(OrderItem).where(OrderItem.order_id == order.id)).all()
    assert len(items) == 1 and items[0].quantity == 2


def test_unknown_variant_is_rejected(session, store):
    lines = [{"variant_id": 999, "quantity": 1, "price": "2500.00"}]
    with pytest.raises(ValueError):
        intake_shopify_order(session, store, shopify_payload(lines=lines))


def test_store_cannot_use_another_stores_variants(session, store):
    other = make_store(session, name="Other", domain="other.myshopify.com", variant_ids=(333, 444))
    with pytest.raises(ValueError):
        intake_shopify_order(session, other, shopify_payload())  # variants 111/222 belong to `store`


def test_same_external_order_id_in_two_stores_is_allowed(session, store):
    other = make_store(session, name="Other", domain="other.myshopify.com", variant_ids=(333, 444))
    lines = [{"variant_id": 333, "quantity": 1, "price": "1000.00"}]
    _, c1 = intake_shopify_order(session, store, shopify_payload(order_id=7))
    _, c2 = intake_shopify_order(session, other, shopify_payload(order_id=7, lines=lines))
    assert c1 and c2


def test_non_pakistani_store_uses_its_own_country(session):
    uk = make_store(session, name="UK Shop", domain="uk.myshopify.com", country="GB",
                    currency="GBP", variant_ids=(555, 666))
    payload = shopify_payload(phone="07400 123456", lines=[{"variant_id": 555, "quantity": 1, "price": "20"}])
    intake_shopify_order(session, uk, payload)
    assert session.scalar(select(Customer.phone)) == "+447400123456"


def sign(body: bytes, secret: str) -> str:
    return base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()


def test_verify_hmac():
    body = b'{"id": 1}'
    assert verify_hmac(body, sign(body, "secret"), "secret")
    assert not verify_hmac(body, sign(body, "secret"), "wrong")
    assert not verify_hmac(b'{"id": 2}', sign(body, "secret"), "secret")


def test_webhook_uses_the_matching_stores_secret(session, store):
    app.dependency_overrides[get_session] = lambda: session
    client = TestClient(app)
    body = json.dumps(shopify_payload()).encode()
    url = "/webhooks/shopify/orders"
    headers = {"X-Shopify-Shop-Domain": "demo.myshopify.com"}

    bad = client.post(url, content=body, headers={**headers, "X-Shopify-Hmac-Sha256": "nope"})
    assert bad.status_code == 401

    unknown = client.post(url, content=body, headers={
        "X-Shopify-Shop-Domain": "ghost.myshopify.com", "X-Shopify-Hmac-Sha256": sign(body, "secret")})
    assert unknown.status_code == 401

    good = client.post(url, content=body, headers={**headers, "X-Shopify-Hmac-Sha256": sign(body, "secret")})
    assert good.status_code == 200 and good.json()["created"] is True
    app.dependency_overrides.clear()