import json

from app.models.tables import ChatDraft, Order, Variant
from app.services.chat_order import handle_incoming
from app.services.messaging import FakeMessenger

PHONE = "+923219999999"


class ScriptedLLM:
    def __init__(self, *replies):
        self.replies = [json.dumps(r) for r in replies]

    def complete(self, system, user):
        return self.replies.pop(0)


def priced_variant(session):
    variant = session.query(Variant).first()
    variant.price, variant.stock = 1000, 5
    session.flush()
    return variant.id


def test_missing_details_are_asked_then_order_is_created(session, store):
    vid, bot = priced_variant(session), FakeMessenger()
    llm = ScriptedLLM(
        {"is_order": True, "variant_id": vid, "quantity": 2},
        {"is_order": True, "name": "Sara", "city": "Lahore", "address": "House 9, Gulberg"},
    )
    assert handle_incoming(session, store, PHONE, "2 chahiye", bot, llm) is None
    order = handle_incoming(session, store, PHONE, "Sara, House 9, Gulberg, Lahore", bot, llm)
    assert (order.status, order.cod_amount, order.source) == ("Confirming", 2000, "whatsapp")
    assert len(bot.sent) == 2 and session.query(ChatDraft).count() == 0


def test_small_talk_creates_nothing(session, store):
    priced_variant(session)
    bot = FakeMessenger()
    handle_incoming(session, store, PHONE, "salam", bot, ScriptedLLM({"is_order": False}))
    assert bot.sent == [] and session.query(Order).count() == 0


def test_unknown_variant_is_never_accepted(session, store):
    priced_variant(session)
    handle_incoming(session, store, PHONE, "x", FakeMessenger(), ScriptedLLM({"is_order": True, "variant_id": 9999}))
    assert "variant_id" not in json.loads(session.query(ChatDraft).one().data)