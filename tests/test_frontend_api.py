import pytest
from fastapi.testclient import TestClient

from app.db import get_session
from app.main import app
from app.services import whatsapp as wa
from app.services.messaging import dev_messenger

H = {"X-Admin-Key": "k"}


@pytest.fixture
def client(session, monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", "k")
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_store_detail_hides_secrets_and_update_keeps_them(client, store):
    body = client.get(f"/stores/{store.id}", headers=H).json()
    assert body["has_shopify_secret"] and "shopify_webhook_secret" not in body
    form = {"name": "New", "shopify_domain": store.shopify_domain, "shopify_webhook_secret": ""}
    assert client.put(f"/stores/{store.id}", json=form, headers=H).status_code == 200
    assert (store.name, store.shopify_webhook_secret) == ("New", "secret")


def test_order_detail(client, order):
    body = client.get(f"/orders/{order.id}", headers=H).json()
    assert body["total"] == 5000 and body["items"][0]["quantity"] == 2
    assert client.get("/orders/999", headers=H).status_code == 404
    assert client.get(f"/orders/{order.id}").status_code == 401


def test_cors_for_frontend(client):
    origin = {"Origin": "http://localhost:5173"}
    r = client.options("/agent/catalog", headers=origin | {
        "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "X-Agent-Key"})
    assert r.status_code == 200
    r = client.get("/health", headers=origin)
    assert r.headers["access-control-expose-headers"] == "Retry-After"


@pytest.mark.parametrize("env, fake", [("dev", True), ("production", False)])
def test_fake_whatsapp_only_in_dev(store, monkeypatch, env, fake):
    monkeypatch.setenv("APP_ENV", env)
    monkeypatch.setenv("DEV_FAKE_WHATSAPP", "1")
    assert (wa.messenger_for_store(store) is dev_messenger) == fake


def test_app_refuses_to_start_with_fake_whatsapp_outside_dev(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DEV_FAKE_WHATSAPP", "1")
    with pytest.raises(RuntimeError, match="DEV_FAKE_WHATSAPP"):
        with TestClient(app):
            pass

def test_cors_allows_test_lab_signature_headers(client):
    r = client.options("/webhooks/shopify/orders", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "X-Shopify-Hmac-Sha256, X-Shopify-Shop-Domain, X-Hub-Signature-256"})
    assert r.status_code == 200