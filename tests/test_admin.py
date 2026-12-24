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