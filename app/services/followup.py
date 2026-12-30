"""Failed delivery follow-up and the customer's preferred delivery time."""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Customer, Order, Shipment, Store
from app.services.templates import text

TIME_WORDS = {"kal", "aaj", "parso", "subah", "dopahar", "shaam", "sham", "raat", "baje",
              "today", "tomorrow", "morning", "afternoon", "evening", "pm", "am"}


def save_preference(session: Session, store: Store, phone: str, message: str, messenger) -> Order | None:
    """After a failed attempt any reply is kept; otherwise only a short message about time."""
    order = session.scalar(
        select(Order).join(Customer, Customer.id == Order.customer_id)
        .where(Order.store_id == store.id, Customer.phone == phone,
               Order.status.in_(("Confirmed", "Packed", "Dispatched")))
        .order_by(Order.id.desc())
    )
    if order is None or not message.strip():
        return None
    failed = session.scalar(select(Shipment.id).where(
        Shipment.order_id == order.id, Shipment.last_status == "delivery_failed")) is not None
    words = re.findall(r"\w+", message.lower())
    if not failed and not (len(words) <= 6 and set(words) & TIME_WORDS):
        return None
    order.delivery_preference = message.strip()[:100]
    messenger.send_text(phone, text(store, "preference_saved", order_id=order.id))
    return order


def failed_deliveries(session: Session, store_id: int) -> list[dict]:
    rows = session.execute(
        select(Order, Customer).join(Customer, Customer.id == Order.customer_id)
        .join(Shipment, Shipment.order_id == Order.id)
        .where(Order.store_id == store_id, Order.status == "Dispatched",
               Shipment.last_status == "delivery_failed")
    ).all()
    return [{"order_id": o.id, "name": c.name, "phone": c.phone, "preference": o.delivery_preference} for o, c in rows]