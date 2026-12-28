import pytest

from app.models.tables import Variant
from app.services.confirmation import handle_reply, parse_intent, start_confirmation
from app.services.intake import intake_shopify_order
from app.services.messaging import FakeMessenger
from tests.conftest import PHONE, shopify_payload


@pytest.mark.parametrize("message", [
    "cancel nahi karna", "cancel mat karna", "no change, confirm",
    "ji kitne ka hai?", "ok but kal bhejna",
])
def test_ambiguous_message_is_left_to_llm(message):
    assert parse_intent(message) is None


@pytest.mark.parametrize("message, intent", [
    ("haan confirm kar dein", "confirm"), ("please cancel my order", "cancel"), ("ji nahi", "cancel"),
])
def test_clear_message_still_works(message, intent):
    assert parse_intent(message) == intent


def test_reply_goes_to_original_not_pending_duplicate(session, store):
    messenger = FakeMessenger()
    original, _ = intake_shopify_order(session, store, shopify_payload(1))
    start_confirmation(session, original, messenger)
    duplicate, _ = intake_shopify_order(session, store, shopify_payload(2))
    session.commit()
    handle_reply(session, store, PHONE, "1", messenger)
    assert (original.status, duplicate.status) == ("Confirmed", "Pending")


def test_line_without_variant_id_is_rejected(session, store):
    session.add(Variant(product_id=1, label="WhatsApp only", stock=5, price=999))
    session.commit()
    line = {"variant_id": None, "quantity": 1, "price": "100.00"}
    with pytest.raises(ValueError, match="no variant_id"):
        intake_shopify_order(session, store, shopify_payload(lines=[line]))