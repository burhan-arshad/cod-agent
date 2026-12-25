from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.models.tables import Order, StatusHistory
from app.services.duplicates import same_address
from app.services.intake import intake_shopify_order
from app.services.orders import call_queue
from app.services.status_machine import can_move
from tests.conftest import shopify_payload

LINE_111 = [{"variant_id": 111, "quantity": 2, "price": "2500.00"}]


@pytest.mark.parametrize(
    "a, b, expected",
    [
        ("House 5, Gali 3, Lahore", "house no 5 gali 3 lahore", True),
        ("House 5, Lahore", "House 6, Lahore", False),
        ("House 5, Lahore", "House 5, Karachi", False),
        ("House 5, Lahore", "HOUSE 5 LAHORE", True),
    ],
)
def test_same_address(a, b, expected):
    assert same_address(a, b) is expected


def test_new_orders_can_be_held_as_pending():
    assert can_move("New", "Pending") and not can_move("New", "Delivered")


def place(session, store, order_id, **kw):
    kw.setdefault("lines", LINE_111)
    return intake_shopify_order(session, store, shopify_payload(order_id=order_id, **kw))[0]


def test_same_order_again_is_flagged_not_deleted(session, store):
    first = place(session, store, 1)
    second = place(session, store, 2)
    assert first.status == "New" and not first.needs_attention
    assert second.status == "Pending" and second.needs_attention and second.duplicate_of == first.id
    assert session.scalar(select(func.count(Order.id))) == 2
    reason = session.scalar(select(StatusHistory.reason).where(StatusHistory.order_id == second.id))
    assert reason == f"suspected duplicate of order #{first.id}"


def test_flagged_duplicate_appears_in_the_call_queue(session, store):
    place(session, store, 1)
    second = place(session, store, 2)
    assert call_queue(session, store.id) == [second]


def test_different_address_is_not_a_duplicate(session, store):
    place(session, store, 1)
    other_address = shopify_payload(order_id=2, lines=LINE_111)
    other_address["shipping_address"]["address1"] = "Flat 12, Model Town"
    second, _ = intake_shopify_order(session, store, other_address)
    assert second.status == "New" and second.duplicate_of is None


def test_different_items_are_not_a_duplicate(session, store):
    place(session, store, 1)
    second = place(session, store, 2, lines=[{"variant_id": 222, "quantity": 2, "price": "2500.00"}])
    assert second.status == "New"
    third = place(session, store, 3, lines=[{"variant_id": 111, "quantity": 3, "price": "2500.00"}])
    assert third.status == "New"


def test_different_customer_is_not_a_duplicate(session, store):
    place(session, store, 1)
    second = place(session, store, 2, phone="03211234567")
    assert second.status == "New"


def test_order_outside_the_time_window_is_not_a_duplicate(session, store):
    first = place(session, store, 1)
    first.created_at = first.created_at - timedelta(minutes=45)
    session.flush()
    assert place(session, store, 2).status == "New"


def test_window_is_a_store_setting(session, store):
    store.duplicate_window_minutes = 120
    first = place(session, store, 1)
    first.created_at = first.created_at - timedelta(minutes=45)
    session.flush()
    assert place(session, store, 2).status == "Pending"


def test_cancelled_earlier_order_does_not_count(session, store):
    first = place(session, store, 1)
    first.status = "Cancelled"
    session.flush()
    assert place(session, store, 2).status == "New"


def test_retried_webhook_is_not_flagged_as_its_own_duplicate(session, store):
    first = place(session, store, 1)
    again, created = intake_shopify_order(session, store, shopify_payload(order_id=1, lines=LINE_111))
    assert not created and again.id == first.id and first.status == "New"