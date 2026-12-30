from app.services.chat_order import handle_incoming
from app.services.courier import MockCourier
from app.services.dispatch import dispatch_confirmed
from app.services.followup import failed_deliveries
from app.services.messaging import FakeMessenger
from app.services.tracking import poll_store
from tests.test_dispatch import confirmed


def test_failed_delivery_collects_preferred_time(session, store, order):
    confirmed(session, order, "Lahore")
    courier, bot = MockCourier(), FakeMessenger()
    dispatch_confirmed(session, store.id, courier, bot)
    courier.statuses[order.tracking_number] = "delivery_failed"
    poll_store(session, store.id, courier, bot)
    handle_incoming(session, store, "03001234567", "shaam 6 baje", bot)
    session.commit()
    assert failed_deliveries(session, store.id)[0]["preference"] == "shaam 6 baje"


def test_ordinary_message_is_not_a_preference(session, store, order):
    confirmed(session, order, "Lahore")
    assert handle_incoming(session, store, "03001234567", "shukriya", FakeMessenger()) is None
    assert order.delivery_preference is None