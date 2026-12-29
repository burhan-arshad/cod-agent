"""Delivery-day reminders: on the expected delivery date, tell the customer the parcel arrives today."""
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.tables import Customer, Order, OrderItem, Store
from app.services.outbox import deliver
from app.services.templates import text
from app.services import whatsapp as wa
from app.services.confirmation import _clean_param
from app.services.messaging import MessengerError
from app.services.orders import order_total

logger = logging.getLogger(__name__)


def validate_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Unknown timezone, for example: Asia/Karachi")
    return value


@dataclass
class ReminderResult:
    sent: int = 0
    failed: int = 0


def _order_total(session: Session, order: Order) -> int:
    return int(session.scalar(
        select(func.coalesce(func.sum(OrderItem.quantity * OrderItem.unit_price), 0))
        .where(OrderItem.order_id == order.id)
    ))


def _send_one(session: Session, store: Store, order: Order, messenger, now: datetime) -> str:
    # Claim first: the UPDATE only succeeds for ONE caller, so two workers can never both send.
    claim = session.execute(
        update(Order)
        .where(Order.id == order.id, Order.reminder_sent_at.is_(None), Order.status == "Dispatched")
        .values(reminder_sent_at=now)
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount != 1:
        session.rollback()
        return "skipped"
    session.commit()

    customer = session.get(Customer, order.customer_id)
    params = [_clean_param(customer.name), str(order.id), f"{store.currency} {_order_total(session, order)}"]
    try:
        status = deliver(session, store, order, messenger, text(store, "reminder", order_id=order.id, name=params[0],
                         total=params[2]), store.reminder_template, params)
        session.commit()
    except MessengerError as e:
        # Give the claim back, so the next run tries again (still the same day).
        session.execute(
            update(Order).where(Order.id == order.id).values(reminder_sent_at=None)
            .execution_options(synchronize_session=False)
        )
        session.commit()
        logger.warning("Reminder for order %s not sent: %s", order.id, e)
        return "failed"
    return "skipped" if status == "manual" else "sent"


def run_reminders(session: Session, now: datetime | None = None) -> ReminderResult:
    """Send every reminder that is due right now. Safe to run as often as you like."""
    now = now or datetime.now(timezone.utc)
    result = ReminderResult()
    stores = session.scalars(select(Store).where(Store.reminder_template.is_not(None))).all()
    for store in stores:
        messenger = wa.messenger_for_store(store)
        if messenger is None:
            continue
        local_now = now.astimezone(ZoneInfo(store.timezone_name))
        if local_now.hour < store.reminder_hour:
            continue
        due = session.scalars(
            select(Order).where(
                Order.store_id == store.id,
                Order.status == "Dispatched",
                Order.expected_delivery_date == local_now.date(),  # only on the day itself
                Order.reminder_sent_at.is_(None),
            )
        ).all()
        for order in due:
            outcome = _send_one(session, store, order, messenger, now)
            if outcome == "sent":
                result.sent += 1
            elif outcome == "failed":
                result.failed += 1
    return result