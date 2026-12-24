import pytest
from sqlalchemy import select

from app.models.tables import StatusHistory
from app.services.confirmation import handle_reply, start_confirmation
from app.services.messaging import FakeMessenger
from app.services.orders import call_queue, record_call_result, transition
from app.services.status_machine import InvalidTransition
from tests.conftest import PHONE, make_store, shopify_payload


def history(session, order):
    return [
        (h.from_status, h.to_status, h.actor)
        for h in session.scalars(
            select(StatusHistory).where(StatusHistory.order_id == order.id).order_by(StatusHistory.id)
        )
    ]


def test_transition_writes_a_history_row(session, order):
    transition(session, order, "Confirming", "bot", "message sent")
    session.flush()
    assert history(session, order) == [("New", "Confirming", "bot")]


def test_invalid_transition_writes_nothing(session, order):
    with pytest.raises(InvalidTransition):
        transition(session, order, "Delivered", "bot")
    session.flush()
    assert history(session, order) == [] and order.status == "New"


def test_bot_flow_is_recorded_with_actors(session, store, order):
    m = FakeMessenger()
    start_confirmation(session, order, m)
    handle_reply(session, store, PHONE, "1", m)
    session.flush()
    assert history(session, order) == [
        ("New", "Confirming", "bot"),
        ("Confirming", "Confirmed", "customer"),
    ]


def test_call_confirmed_on_pending_order_goes_through_confirming(session, order):
    order.status, order.needs_attention = "Pending", True
    record_call_result(session, order, "confirmed", "Ali", new_address="New House 9")
    session.flush()
    assert order.status == "Confirmed" and not order.needs_attention
    assert order.shipping_address == "New House 9"
    assert history(session, order) == [
        ("Pending", "Confirming", "human:Ali"),
        ("Confirming", "Confirmed", "human:Ali"),
    ]


def test_call_cancelled(session, order):
    order.status, order.needs_attention = "Confirming", True
    record_call_result(session, order, "cancelled", "Ali")
    assert order.status == "Cancelled" and not order.needs_attention


def test_no_answer_moves_to_pending_and_counts_attempts(session, order):
    order.status = "Confirming"
    record_call_result(session, order, "no_answer", "Ali")
    assert order.status == "Pending" and order.needs_attention and order.call_attempts == 1
    record_call_result(session, order, "no_answer", "Ali")
    assert order.status == "Pending" and order.call_attempts == 2


def test_call_result_on_finished_order_is_rejected(session, order):
    order.status = "Dispatched"
    with pytest.raises(ValueError):
        record_call_result(session, order, "confirmed", "Ali")
    with pytest.raises(ValueError):
        record_call_result(session, order, "maybe", "Ali")


def test_call_queue_has_only_orders_that_need_a_human(session, store, order):
    assert call_queue(session, store.id) == []
    order.status, order.needs_attention = "Confirming", True
    assert call_queue(session, store.id) == [order]
    order.needs_attention = False
    assert call_queue(session, store.id) == []
    order.status = "Pending"
    assert call_queue(session, store.id) == [order]


def test_call_queue_is_per_store(session, store, order):
    from app.services.intake import intake_shopify_order
    other = make_store(session, name="Other", domain="other.myshopify.com", variant_ids=(333, 444))
    other_order, _ = intake_shopify_order(
        session, other, shopify_payload(order_id=9, lines=[{"variant_id": 333, "quantity": 1, "price": "10"}])
    )
    order.status = other_order.status = "Pending"
    assert call_queue(session, store.id) == [order]