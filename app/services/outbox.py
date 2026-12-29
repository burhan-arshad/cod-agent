"""Every WhatsApp message goes through here: logged, 24h window checked, paid templates off by default."""
import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.tables import Customer, Message, Order, Store

FREE_LIMIT = 1000  # free service messages per business number per month
WARN_AT = 900


def record(session: Session, store_id: int, phone: str, status: str, body: str, order_id: int | None = None) -> None:
    session.add(Message(store_id=store_id, phone=phone, status=status, body=body, order_id=order_id))


def window_open(session: Session, store: Store, phone: str) -> bool:
    """WhatsApp allows free-form messages for 24h after the customer's last message."""
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    return session.scalar(
        select(Message.id).where(Message.store_id == store.id, Message.phone == phone,
                                 Message.status == "in", Message.created_at >= since).limit(1)
    ) is not None


def deliver(session: Session, store: Store, order: Order, messenger, text: str,
            template: str | None, params: list[str], buttons: tuple[str, ...] = ()) -> str:
    """Business-started message. Returns 'service', 'template' or 'manual' (seller sends it by hand)."""
    phone = session.get(Customer, order.customer_id).phone
    if messenger and window_open(session, store, phone):
        if buttons:
            messenger.send_buttons(phone, text, buttons)
        else:
            messenger.send_text(phone, text)
        status = "service"
    elif template and os.getenv("ALLOW_PAID_TEMPLATES") == "1":
        messenger.send_template(phone, template, store.template_language, params)
        status = "template"
    else:
        status = "manual"
    record(session, store.id, phone, status, text, order.id)
    return status


class LoggingMessenger:
    """Wraps a messenger so the bot's replies are logged and counted."""

    def __init__(self, inner, session: Session, store_id: int):
        self.inner, self.session, self.store_id = inner, session, store_id

    def send_text(self, phone: str, text: str) -> None:
        self.inner.send_text(phone, text)
        record(self.session, self.store_id, phone, "service", text)

    def send_buttons(self, phone: str, text: str, buttons: tuple[str, ...]) -> None:
        self.inner.send_buttons(phone, text, buttons)
        record(self.session, self.store_id, phone, "service", text)


def service_count_this_month(session: Session, store_id: int) -> int:
    start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return session.scalar(
        select(func.count(Message.id)).where(
            Message.store_id == store_id, Message.status == "service", Message.created_at >= start)
    )