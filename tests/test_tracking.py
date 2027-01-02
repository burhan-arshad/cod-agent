
from app.services.chat_order import handle_incoming
from app.services.courier import MockCourier
from app.services.dispatch import dispatch_confirmed
from app.services.messaging import FakeMessenger
from app.services.outbox import record
from app.services.tracking import poll_store
from tests.test_dispatch import confirmed


def test_dispatch_and_updates_are_sent_once(session, store, order):
    confirmed(session, order, "Lahore")
    record(session, store.id, "+923001234567", "in", "")
    session.flush()
    courier, bot = MockCourier(), FakeMessenger()
    dispatch_confirmed(session, store.id, courier, bot)
    courier.statuses[order.tracking_number] = "out_for_delivery"
    assert poll_store(session, store.id, courier, bot) == 1
    assert poll_store(session, store.id, courier, bot) == 0
    courier.statuses[order.tracking_number] = "delivered"
    poll_store(session, store.id, courier, bot)
    assert (order.status, len(bot.sent)) == ("Delivered", 3)  # packing, dispatched, out for delivery


def test_status_question_is_answered(session, store, order):
    bot = FakeMessenger()
    assert handle_incoming(session, store, "03001234567", "Status?", bot) == order
    assert len(bot.sent) == 1
