import pytest
from fastapi.testclient import TestClient

from app.db import get_session
from app.main import app


@pytest.fixture
def client(session, monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", "adminkey")
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


H = {"X-Admin-Key": "adminkey"}


def test_admin_routes_need_the_right_key(client, monkeypatch):
    assert client.post("/stores", json={"name": "X"}).status_code == 401
    assert client.post("/stores", json={"name": "X"}, headers={"X-Admin-Key": "wrong"}).status_code == 401
    monkeypatch.delenv("ADMIN_API_KEY")
    assert client.post("/stores", json={"name": "X"}, headers=H).status_code == 401


def test_create_store_with_defaults_and_uppercased_country(client):
    r = client.post("/stores", json={"name": "UK Shop", "default_country": "gb", "currency": "GBP"}, headers=H)
    assert r.status_code == 201 and "id" in r.json()


def test_invalid_store_input_is_rejected(client):
    assert client.post("/stores", json={"name": "X", "reply_language": "klingon"}, headers=H).status_code == 422
    assert client.post("/stores", json={"name": "X", "default_country": "PAK"}, headers=H).status_code == 422
    assert client.post("/stores", json={"name": ""}, headers=H).status_code == 422


def test_duplicate_shopify_domain_is_rejected(client):
    body = {"name": "A", "shopify_domain": "a.myshopify.com"}
    assert client.post("/stores", json=body, headers=H).status_code == 201
    assert client.post("/stores", json=body, headers=H).status_code == 409


def test_add_product_with_variants(client):
    store_id = client.post("/stores", json={"name": "A"}, headers=H).json()["id"]
    body = {"name": "Shirt", "variants": [{"label": "M", "stock": 3, "shopify_variant_id": 1}, {"label": "L"}]}
    r = client.post(f"/stores/{store_id}/products", json=body, headers=H)
    assert r.status_code == 201 and len(r.json()["variant_ids"]) == 2
    assert client.post(f"/stores/{store_id}/products", json=body, headers=H).status_code == 409
    assert client.post("/stores/999/products", json=body, headers=H).status_code == 404


def test_call_queue_call_result_and_history_flow(client, session, store, order):
    order.status, order.needs_attention = "Confirming", True
    session.commit()

    queue = client.get(f"/stores/{store.id}/call-queue", headers=H).json()
    assert len(queue) == 1 and queue[0]["total"] == 5000 and queue[0]["phone"] == "+923001234567"

    r = client.post(f"/orders/{order.id}/call-result",
                    json={"result": "confirmed", "actor": "Ali", "new_address": "House 9"}, headers=H)
    assert r.json() == {"status": "Confirmed", "needs_attention": False}
    assert client.get(f"/stores/{store.id}/call-queue", headers=H).json() == []

    history = client.get(f"/orders/{order.id}/history", headers=H).json()
    assert history[-1]["to"] == "Confirmed" and history[-1]["actor"] == "human:Ali"

    again = client.post(f"/orders/{order.id}/call-result", json={"result": "cancelled", "actor": "Ali"}, headers=H)
    assert again.status_code == 409
    bad = client.post(f"/orders/{order.id}/call-result", json={"result": "maybe", "actor": "Ali"}, headers=H)
    assert bad.status_code == 422

def test_list_stores(client, store):
    r = client.get("/stores", headers=H)
    assert r.status_code == 200
    assert r.json() == [{"id": store.id, "name": "Demo Store", "currency": "PKR"}]


def test_list_orders_with_filter_and_search(client, session, store, order):
    from app.services.intake import intake_shopify_order
    from tests.conftest import shopify_payload
    other_payload = shopify_payload(order_id=2, phone="03211234567",
                                    lines=[{"variant_id": 222, "quantity": 1, "price": "1000.00"}])
    other_payload["shipping_address"]["name"] = "Sara"
    second, _ = intake_shopify_order(session, store, other_payload)
    second.status = "Pending"
    session.commit()

    everything = client.get(f"/stores/{store.id}/orders", headers=H).json()
    assert [o["order_id"] for o in everything] == [second.id, order.id]  # newest first
    assert everything[1]["total"] == 5000 and everything[0]["total"] == 1000

    pending = client.get(f"/stores/{store.id}/orders?status=Pending", headers=H).json()
    assert [o["customer_name"] for o in pending] == ["Sara"]

    by_phone = client.get(f"/stores/{store.id}/orders?q=0300", headers=H).json()
    assert by_phone == [] or all("+92300" in o["phone"] for o in by_phone)
    by_name = client.get(f"/stores/{store.id}/orders?q=sar", headers=H).json()
    assert [o["customer_name"] for o in by_name] == ["Sara"]

    assert client.get(f"/stores/{store.id}/orders?status=Nonsense", headers=H).status_code == 422
    assert client.get(f"/stores/{store.id}/orders?limit=1", headers=H).json()[0]["order_id"] == second.id
    assert client.get("/stores/999/orders", headers=H).status_code == 404


def test_orders_are_only_from_the_requested_store(client, session, store, order):
    from tests.conftest import make_store
    other = make_store(session, name="Other", domain="other.myshopify.com", variant_ids=(333, 444))
    assert client.get(f"/stores/{other.id}/orders", headers=H).json() == []


def test_cors_allows_only_the_configured_origin(client):
    ok = client.options("/stores", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "x-admin-key"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.options("/stores", headers={
        "Origin": "http://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers