import pytest

from app.models.tables import Message
from app.services import outbox
from app.services.confirmation import start_confirmation
from app.services.messaging import FakeMessenger

REAL_WINDOW = outbox.window_open  # saved before the autouse fixture replaces it


@pytest.fixture(autouse=True)
def real_rules(monkeypatch):
    monkeypatch.setattr(outbox, "window_open", REAL_WINDOW)
    monkeypatch.delenv("ALLOW_PAID_TEMPLATES", raising=False)


def test_closed_window_goes_to_manual_list_even_with_template(session, store, order):
    store.confirmation_template = "confirm_v1"
    messenger = FakeMessenger()
    start_confirmation(session, order, messenger)
    session.commit()
    assert messenger.sent == []
    assert session.query(Message).one().status == "manual"
    assert order.status == "Confirming"


def test_open_window_sends_free_text_and_is_counted(session, store, order):
    outbox.record(session, store.id, "+923001234567", "in", "")
    session.flush()
    messenger = FakeMessenger()
    start_confirmation(session, order, messenger)
    session.commit()
    assert len(messenger.sent) == 1
    assert outbox.service_count_this_month(session, store.id) == 1