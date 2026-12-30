"""Ask the courier where parcels are, move orders on, and tell the customer."""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Customer, Order, Shipment, Store
from app.services.messaging import MessengerError
from app.services.orders import transition
from app.services.outbox import deliver
from app.services.templates import text

STATUS_WORDS = {"status", "tracking", "delivery updates"}


def notify(session: Session, order: Order, messenger, key: str, buttons: tuple[str, ...] = ()) -> None:
    store = session.get(Store, order.store_id)
    message = text(store, key, order_id=order.id, tracking=order.tracking_number or "-", status=order.status)
    try:
        deliver(session, store, order, messenger, message, None, [], buttons=buttons)
    except MessengerError:  # sending failed: the seller can send it by hand
        deliver(session, store, order, None, message, None, [])


def poll_store(session: Session, store_id: int, courier, messenger) -> int:
    """Returns how many parcels changed. The courier reports: out_for_delivery, delivered, returned."""
    rows = session.execute(
        select(Shipment, Order).join(Order, Order.id == Shipment.order_id)
        .where(Shipment.store_id == store_id, Shipment.state == "booked", Order.status == "Dispatched")
    ).all()
    changed = 0
    for shipment, order in rows:
        status = courier.track(order.tracking_number)
        if status is None or status == shipment.last_status:
            continue
        shipment.last_status = status
        if status in ("out_for_delivery", "delivery_failed"):
            notify(session, order, messenger, status)
        elif status in ("delivered", "returned"):
            transition(session, order, status.capitalize(), "courier", "status poll")
        changed += 1
        session.commit()
    return changed


def answer_status(session: Session, store: Store, phone: str, message: str, messenger) -> Order | None:
    """Reply to 'status' with the customer's latest order. None if this is not a status question."""
    words = " ".join(re.findall(r"\w+", message.lower()))
    if words not in STATUS_WORDS:
        return None
    order = session.scalar(
        select(Order).join(Customer, Customer.id == Order.customer_id)
        .where(Order.store_id == store.id, Customer.phone == phone).order_by(Order.id.desc())
    )
    if order is not None:
        messenger.send_text(phone, text(store, "order_status", order_id=order.id, status=order.status,
                                        tracking=order.tracking_number or "-"))
    return order