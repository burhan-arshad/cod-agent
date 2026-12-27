import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import get_session
from app.main import app
from app.models.tables import StatusHistory, Variant
from app.services.confirmation import handle_reply, start_confirmation
from app.services.intake import intake_shopify_order
from app.services.messaging import FakeMessenger
from app.services.orders import record_call_result, transition
from app.services.stock import InsufficientStock
from tests.conftest import PHONE, shopify_payload


def stock_of(session, label="Size 38"):
    return session.scalar(select(Variant.stock).where(Variant.label == label))


def set_stock(session, value, label="Size 38"):
    variant = session.scalar(select(Variant).where(Variant.label == label))
    variant.stock = value
    session.flush()


def confirm(session, order):
    transition(session, order, "Confirming", "bot")
    transition(session, order, "Confirmed", "bot")


def test_confirming_takes_stock(session, order):
    assert stock_of(session) == 5
    confirm(session, order)
    assert stock_of(session) == 3 and order.stock_reserved


def test_cancel_after_confirm_gives_stock_back(session, order):
    confirm(session, order)
    transition(session, order, "Cancelled", "human:Ali")
    assert stock_of(session) == 5 and not order.stock_reserved


def test_return_gives_stock_back_but_delivery_does_not(session, order):
    confirm(session, order)
    for step in ("Packed", "Dispatched", "Returned"):
        transition(session, order, step, "human:Ali")
    assert stock_of(session) == 5 and not order.stock_reserved


def test_delivered_keeps_the_stock_taken(session, order):
    confirm(session, order)
    for step in ("Packed", "Dispatched", "Delivered"):
        transition(session, order, step, "human:Ali")
    assert stock_of(session) == 3 and order.stock_reserved


def test_cancelling_an_unconfirmed_order_changes_no_stock(session, order):
    transition(session, order, "Cancelled", "human:Ali")
    assert stock_of(session) == 5


def test_not_enough_stock_blocks_confirmation_and_changes_nothing(session, order):
    set_stock(session, 1)
    transition(session, order, "Confirming", "bot")
    with pytest.raises(InsufficientStock):
        transition(session, order, "Confirmed", "bot")
    assert order.status == "Confirming" and not order.stock_reserved and stock_of(session) == 1
    rows = session.scalars(select(StatusHistory.to_status).where(StatusHistory.order_id == order.id)).all()
    assert rows == ["Confirming"]


def test_two_items_one_short_takes_nothing(session, store):
    payload = shopify_payload(order_id=7, lines=[
        {"variant_id": 111, "quantity": 2, "price": "2500.00"},
        {"variant_id": 222, "quantity": 4, "price": "2500.00"},
    ])
    order, _ = intake_shopify_order(session, store, payload)
    set_stock(session, 3, "Size 39")
    transition(session, order, "Confirming", "bot")
    with pytest.raises(InsufficientStock):
        transition(session, order, "Confirmed", "bot")
    assert stock_of(session, "Size 38") == 5 and stock_of(session, "Size 39") == 3


def test_customer_confirms_but_stock_is_short_goes_to_a_human(session, store, order):
    set_stock(session, 1)
    m = FakeMessenger()
    start_confirmation(session, order, m)
    handle_reply(session, store, PHONE, "1", m)
    assert order.status == "Confirming" and order.needs_attention
    assert order.customer_note == "Customer confirmed but stock is short"
    assert "rabta karegi" in m.sent[-1][1]


def test_call_confirm_fails_clearly_when_stock_is_short(session, order):
    set_stock(session, 1)
    order.status, order.needs_attention = "Confirming", True
    with pytest.raises(InsufficientStock):
        record_call_result(session, order, "confirmed", "Ali")


def test_terminal_statuses_clear_needs_attention(session, order):
    transition(session, order, "Confirming", "bot")
    order.needs_attention = True
    transition(session, order, "Cancelled", "human:Ali")
    assert not order.needs_attention


H = {"X-Admin-Key": "adminkey"}


@pytest.fixture
def client(session, monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", "adminkey")
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_status_endpoint_full_lifecycle(client, session, order):
    confirm(session, order)
    session.commit()
    url = f"/orders/{order.id}/status"

    r = client.post(url, json={"status": "Packed", "actor": "Ali"}, headers=H)
    assert r.json() == {"status": "Packed", "stock_reserved": True}
    r = client.post(url, json={"status": "Dispatched", "actor": "Ali", "tracking_number": "TRK123"}, headers=H)
    assert r.json()["status"] == "Dispatched"
    assert client.post(url, json={"status": "Cancelled", "actor": "Ali"}, headers=H).status_code == 409
    r = client.post(url, json={"status": "Returned", "actor": "Ali", "reason": "refused at door"}, headers=H)
    assert r.json() == {"status": "Returned", "stock_reserved": False}
    assert stock_of(session) == 5

    history = client.get(f"/orders/{order.id}/history", headers=H).json()
    assert history[-1]["to"] == "Returned" and history[-1]["reason"] == "refused at door"
    orders = client.get(f"/stores/{order.store_id}/orders", headers=H).json()
    assert orders[0]["tracking_number"] == "TRK123"


def test_status_endpoint_rules(client, session, order):
    session.commit()  # real requests are committed; a rollback must not wipe the order
    url = f"/orders/{order.id}/status"
    assert client.post(url, json={"status": "Delivered", "actor": "Ali"}, headers=H).status_code == 409
    assert client.post(url, json={"status": "Confirmed", "actor": "Ali"}, headers=H).status_code == 422
    assert client.post(url, json={"status": "Packed", "actor": "Ali", "tracking_number": "X"}, headers=H).status_code == 422
    assert client.post("/orders/999/status", json={"status": "Packed", "actor": "Ali"}, headers=H).status_code == 404
    assert client.post(url, json={"status": "Packed", "actor": "Ali"}).status_code == 401


def test_cancel_from_packed_returns_stock_through_the_api(client, session, order):
    confirm(session, order)
    transition(session, order, "Packed", "human:Ali")
    session.commit()
    r = client.post(f"/orders/{order.id}/status", json={"status": "Cancelled", "actor": "Ali"}, headers=H)
    assert r.json() == {"status": "Cancelled", "stock_reserved": False}
    assert stock_of(session) == 5


def test_call_result_confirm_with_short_stock_returns_409_and_rolls_back(client, session, order):
    set_stock(session, 1)
    order.status, order.needs_attention = "Pending", True
    session.commit()
    r = client.post(f"/orders/{order.id}/call-result", json={"result": "confirmed", "actor": "Ali"}, headers=H)
    assert r.status_code == 409 and "Not enough stock" in r.json()["detail"]
    session.refresh(order)
    assert order.status == "Pending"


def test_products_list_and_set_stock(client, session, store):
    products = client.get(f"/stores/{store.id}/products", headers=H).json()
    assert products[0]["name"] == "Product A"
    variant_id = products[0]["variants"][0]["variant_id"]
    assert products[0]["variants"][0]["stock"] == 5

    assert client.post(f"/variants/{variant_id}/stock", json={"stock": 12}, headers=H).json()["stock"] == 12
    assert client.post(f"/variants/{variant_id}/stock", json={"stock": -1}, headers=H).status_code == 422
    assert client.post("/variants/999/stock", json={"stock": 1}, headers=H).status_code == 404
    assert client.get("/stores/999/products", headers=H).status_code == 404