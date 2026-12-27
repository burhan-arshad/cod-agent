import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import get_session
from app.main import app
from app.models.tables import Customer, Order, OrderItem, Store, Variant
from app.services import whatsapp as wa
from app.services.agent_keys import hash_agent_key, new_agent_key
from app.services.messaging import FakeMessenger
from tests.conftest import make_store

ADMIN = {"X-Admin-Key": "adminkey"}


@pytest.fixture
def client(session, monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", "adminkey")
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def priced(session, store):
    for variant in session.scalars(select(Variant)):
        variant.price = 2500
    session.commit()
    return store


@pytest.fixture
def key(client, priced):
    r = client.post(f"/stores/{priced.id}/agent-key", headers=ADMIN)
    return {"X-Agent-Key": r.json()["agent_key"]}


def variant_ids(session):
    return [v.id for v in session.scalars(select(Variant).order_by(Variant.id))]


def body(session, external_id="wa-1", items=None, **kw):
    v38 = variant_ids(session)[0]
    data = {"external_id": external_id, "customer_name": "Sara", "phone": "0321 1234567",
            "address": "Flat 4, Model Town, Lahore",
            "items": items if items is not None else [{"variant_id": v38, "quantity": 2}]}
    data.update(kw)
    return data


# ---------- keys
def test_keys_are_random_and_only_the_hash_is_stored(client, session, priced):
    assert new_agent_key() != new_agent_key() and new_agent_key().startswith("cvk_")
    r = client.post(f"/stores/{priced.id}/agent-key", headers=ADMIN)
    issued = r.json()["agent_key"]
    session.refresh(priced)
    assert priced.agent_key_hash == hash_agent_key(issued) and issued not in priced.agent_key_hash
    assert client.post("/stores/999/agent-key", headers=ADMIN).status_code == 404
    assert client.post(f"/stores/{priced.id}/agent-key").status_code == 401


def test_new_key_replaces_the_old_one(client, priced):
    first = client.post(f"/stores/{priced.id}/agent-key", headers=ADMIN).json()["agent_key"]
    second = client.post(f"/stores/{priced.id}/agent-key", headers=ADMIN).json()["agent_key"]
    assert client.get("/agent/catalog", headers={"X-Agent-Key": first}).status_code == 401
    assert client.get("/agent/catalog", headers={"X-Agent-Key": second}).status_code == 200


def test_agent_routes_need_a_valid_agent_key(client, key):
    assert client.get("/agent/catalog").status_code == 401
    assert client.get("/agent/catalog", headers={"X-Agent-Key": "cvk_wrong"}).status_code == 401
    assert client.get("/agent/catalog", headers=ADMIN).status_code == 401  # the admin key is not an agent key


def test_agent_key_does_not_open_admin_routes(client, key):
    assert client.get("/stores", headers=key).status_code == 401
    assert client.get("/stores/1/orders", headers=key).status_code == 401


# ---------- catalog
def test_catalog_shows_only_the_agents_own_store(client, session, priced, key):
    other = make_store(session, name="Other", domain="o.myshopify.com", variant_ids=(333, 444))
    items = client.get("/agent/catalog", headers=key).json()
    assert [i["label"] for i in items] == ["Size 38", "Size 39"]
    assert items[0] == {"variant_id": items[0]["variant_id"], "product": "Product A",
                        "label": "Size 38", "price": 2500, "stock": 5}
    assert len(items) == 2 and other.id != priced.id


# ---------- import
def test_import_creates_a_whatsapp_order_priced_from_the_catalog(client, session, priced, key):
    r = client.post("/agent/orders/import", json=body(session), headers=key)
    assert r.status_code == 200 and r.json()["created"] is True and r.json()["status"] == "New"
    order = session.get(Order, r.json()["order_id"])
    assert order.source == "whatsapp" and order.external_id == "wa-1"
    assert order.shipping_address == "Flat 4, Model Town, Lahore"
    item = session.scalar(select(OrderItem).where(OrderItem.order_id == order.id))
    assert (item.quantity, item.unit_price) == (2, 2500)
    assert session.scalar(select(Customer.phone)) == "+923211234567"


def test_importing_the_same_order_twice_creates_it_once(client, session, priced, key):
    first = client.post("/agent/orders/import", json=body(session), headers=key).json()
    again = client.post("/agent/orders/import", json=body(session), headers=key).json()
    assert again["created"] is False and again["order_id"] == first["order_id"]
    assert session.scalar(select(func.count(Order.id))) == 1


def test_same_variant_listed_twice_is_merged(client, session, priced, key):
    v38 = variant_ids(session)[0]
    items = [{"variant_id": v38, "quantity": 1}, {"variant_id": v38, "quantity": 2}]
    r = client.post("/agent/orders/import", json=body(session, items=items), headers=key).json()
    rows = session.scalars(select(OrderItem).where(OrderItem.order_id == r["order_id"])).all()
    assert len(rows) == 1 and rows[0].quantity == 3


@pytest.mark.parametrize("change", [
    {"items": []},
    {"items": [{"variant_id": 1, "quantity": 0}]},
    {"phone": "12"},
    {"phone": "not a number"},
    {"address": "Lhr"},
    {"customer_name": ""},
    {"external_id": "has spaces"},
    {"items": [{"variant_id": 9999, "quantity": 1}]},
])
def test_bad_orders_are_rejected(client, session, priced, key, change):
    r = client.post("/agent/orders/import", json=body(session, **change), headers=key)
    assert r.status_code == 422
    assert session.scalar(select(func.count(Order.id))) == 0


def test_variant_without_a_price_is_rejected(client, session, priced, key):
    session.scalar(select(Variant).order_by(Variant.id)).price = None
    session.commit()
    r = client.post("/agent/orders/import", json=body(session), headers=key)
    assert r.status_code == 422 and "no price" in r.json()["detail"]


def test_agent_cannot_order_another_stores_variants(client, session, priced, key):
    other = make_store(session, name="Other", domain="o.myshopify.com", variant_ids=(333, 444))
    foreign = session.scalar(select(Variant).where(Variant.shopify_variant_id == 333)).id
    r = client.post("/agent/orders/import", json=body(session, items=[{"variant_id": foreign, "quantity": 1}]), headers=key)
    assert r.status_code == 422 and "Unknown variant" in r.json()["detail"]


def test_price_cannot_be_chosen_by_the_agent(client, session, priced, key):
    data = body(session)
    data["items"][0]["unit_price"] = 1  # an extra field the agent should not be able to use
    r = client.post("/agent/orders/import", json=data, headers=key).json()
    item = session.scalar(select(OrderItem).where(OrderItem.order_id == r["order_id"]))
    assert item.unit_price == 2500


# ---------- it behaves like every other order
def test_new_import_gets_its_confirmation_when_whatsapp_is_connected(client, session, priced, key, monkeypatch):
    priced.whatsapp_phone_number_id, priced.whatsapp_access_token = "PN1", "token-123456"
    priced.confirmation_template = "order_confirmation"
    session.commit()
    messenger = FakeMessenger()
    monkeypatch.setattr(wa, "messenger_for_store", lambda store: messenger)
    r = client.post("/agent/orders/import", json=body(session), headers=key).json()
    assert r["confirmation_sent"] is True and session.get(Order, r["order_id"]).status == "Confirming"
    assert messenger.templates[0]["params"][0] == "Sara"


def test_duplicate_detection_works_across_sources(client, session, priced, key, order):
    # `order` came from Shopify: variant 38, quantity 2, "House 5, Lahore", phone 0300 1234567
    v38 = variant_ids(session)[0]
    same = body(session, external_id="wa-2", customer_name="Ali", phone="03001234567", address="House 5, Lahore",
                items=[{"variant_id": v38, "quantity": 2}])
    session.commit()
    r = client.post("/agent/orders/import", json=same, headers=key).json()
    imported = session.get(Order, r["order_id"])
    assert imported.status == "Pending" and imported.duplicate_of == order.id and imported.needs_attention


# ---------- catalog prices (admin side)
def test_prices_can_be_set_with_the_product_or_later(client, session, store):
    product = client.post(f"/stores/{store.id}/products", headers=ADMIN, json={
        "name": "Shirt", "variants": [{"label": "M", "price": 1800}, {"label": "L"}]}).json()
    listed = client.get(f"/stores/{store.id}/products", headers=ADMIN).json()[-1]["variants"]
    assert [v["price"] for v in listed] == [1800, None]
    later = product["variant_ids"][1]
    assert client.post(f"/variants/{later}/price", json={"price": 1900}, headers=ADMIN).json()["price"] == 1900
    assert client.post(f"/variants/{later}/price", json={"price": -5}, headers=ADMIN).status_code == 422
    assert client.post("/variants/999/price", json={"price": 5}, headers=ADMIN).status_code == 404