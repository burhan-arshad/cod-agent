import pytest

from app.services.confirmation import handle_reply, parse_intent, start_confirmation
from app.services.messaging import FakeMessenger
from app.services.status_machine import InvalidTransition
from tests.conftest import PHONE


@pytest.mark.parametrize(
    "message, expected",
    [
        ("1", "confirm"), ("2", "change"), ("3", "cancel"),
        ("Haan ji", "confirm"), ("nahi", "cancel"), ("nahi, confirm nahi", "cancel"),
        ("ji nahi", "cancel"), ("pata nahi yaar sochna parega", None),
        ("address change nahi karna", None), ("address change karna hai", "change"),
        ("order 3 din mein chahiye", None), ("hello", None),
    ],
)
def test_parse_intent(message, expected):
    assert parse_intent(message) == expected


def started(session, order):
    m = FakeMessenger()
    start_confirmation(session, order, m)
    return m


def test_start_sends_summary_with_store_currency(session, order):
    m = started(session, order)
    phone, text = m.sent[0]
    assert order.status == "Confirming" and phone == PHONE
    assert "Size 38) x 2 = PKR 5000" in text and "Total: PKR 5000" in text


def test_summary_language_follows_the_store(session, store, order):
    store.reply_language = "english"
    m = started(session, order)
    assert m.sent[0][1].startswith("Hello Ali!") and "3 = Cancel" in m.sent[0][1]


def test_confirm_cancel_and_change(session, store, order):
    m = started(session, order)
    handle_reply(session, store, "923001234567", "2", m)
    assert order.status == "Confirming" and order.needs_attention and order.customer_note == "2"
    order.needs_attention = False
    handle_reply(session, store, PHONE, "1", m)
    assert order.status == "Confirmed"


def test_cancel_reply(session, store, order):
    m = started(session, order)
    handle_reply(session, store, PHONE, "3", m)
    assert order.status == "Cancelled"


def test_unclear_reply_sends_help_in_store_language(session, store, order):
    store.reply_language = "english"
    m = started(session, order)
    handle_reply(session, store, PHONE, "hello", m)
    assert order.status == "Confirming" and "did not understand" in m.sent[-1][1]


def test_unknown_phone_and_finished_orders_are_ignored(session, store, order):
    m = started(session, order)
    assert handle_reply(session, store, "03211111111", "1", m) is None
    handle_reply(session, store, PHONE, "1", m)
    assert handle_reply(session, store, PHONE, "3", m) is None
    assert order.status == "Confirmed"


def test_other_store_cannot_reply_to_this_order(session, store, order):
    from tests.conftest import make_store
    other = make_store(session, name="Other", domain="other.myshopify.com", variant_ids=(333, 444))
    m = started(session, order)
    assert handle_reply(session, other, PHONE, "1", m) is None
    assert order.status == "Confirming"


def test_cannot_start_confirmation_after_dispatch(session, order):
    order.status = "Dispatched"
    with pytest.raises(InvalidTransition):
        start_confirmation(session, order, FakeMessenger())