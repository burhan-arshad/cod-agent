from app.models.tables import Message
from app.services.chat_order import handle_incoming
from app.services.confirmation import start_confirmation
from app.services.messaging import FakeMessenger


def test_site_button_shows_summary_and_clears_manual(session, store, order, monkeypatch):
    from app.services import outbox
    monkeypatch.setattr(outbox, "window_open", lambda *a: False)
    start_confirmation(session, order, FakeMessenger())  # goes to the manual list
    session.commit()
    monkeypatch.setattr(outbox, "window_open", lambda *a: True)  # the customer has now written
    bot = FakeMessenger()
    assert handle_incoming(session, store, "923001234567", "Send my order details", bot) == order
    session.commit()
    assert order.status == "Confirming" and len(bot.sent) == 1
    assert session.query(Message).filter_by(status="manual").count() == 0