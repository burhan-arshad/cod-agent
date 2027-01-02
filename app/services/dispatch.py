
"""Book all confirmed orders, without ever booking the same order twice."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.tables import Customer, Order, Shipment
from app.services.courier import BookingRejected, CourierTimeout
from app.services.orders import order_total, transition
from app.services.tracking import notify
from app.services.orders import order_lines

STUCK_AFTER = timedelta(minutes=5)  # a "booking" row this old means the app stopped mid-way


def _claim(session: Session, order: Order) -> tuple[Shipment | None, bool]:
    """Returns (shipment, check_first). None means someone else has this order."""
    shipment = session.scalar(select(Shipment).where(Shipment.order_id == order.id))
    now = datetime.now(timezone.utc)
    if shipment is None:
        shipment = Shipment(order_id=order.id, store_id=order.store_id, state="booking")
        session.add(shipment)
        try:
            session.commit()
        except IntegrityError:  # double click: the other request won
            session.rollback()
            return None, False
        return shipment, False
    check_first = shipment.state != "failed"
    claimed = session.execute(
        update(Shipment).where(
            Shipment.id == shipment.id,
            or_(Shipment.state.in_(("failed", "unknown")),
                (Shipment.state == "booking") & (Shipment.updated_at < now - STUCK_AFTER)),
        ).values(state="booking", updated_at=now)
    ).rowcount
    session.commit()
    return (shipment, check_first) if claimed else (None, False)


def dispatch_confirmed(session, store_id, courier, messenger=None) -> dict:
    orders = session.scalars(
        select(Order).where(Order.store_id == store_id, Order.status.in_(("Confirmed", "Packed")),
                            Order.tracking_number.is_(None)).order_by(Order.id)
    ).all()
    result = {"booked": 0, "failed": 0, "unknown": 0}
    for order in orders:
        shipment, check_first = _claim(session, order)
        if shipment is None:
            continue
        reference = f"PAKKA-{store_id}-{order.id}"
        try:
            tracking = courier.find(reference) if check_first else None  # never retry blindly
            if tracking is None:
                if not order.city:
                    raise BookingRejected("City is missing")
                customer = session.get(Customer, order.customer_id)
                if not check_first:  # first attempt only, so a retry does not message again
                    notify(session, order, messenger, "packing")
                lines = order_lines(session, order)
                tracking = courier.book(
                    reference, name=customer.name, phone=customer.phone, address=order.shipping_address,
                    city=order.city, cod_amount=order_total(session, order),
                    items=sum(line["quantity"] for line in lines),
                    description=", ".join(f'{line["product"]} {line["label"]}' for line in lines))
        except BookingRejected as e:
            shipment.state, shipment.error = "failed", str(e)[:255]
        except CourierTimeout as e:
            shipment.state, shipment.error = "unknown", str(e)[:255]
        else:
            shipment.state, shipment.error = "booked", None
            order.tracking_number = tracking
            if order.status == "Confirmed":
                transition(session, order, "Packed", "dispatch", "courier booked")
            transition(session, order, "Dispatched", "dispatch", tracking)
            notify(session, order, messenger, "dispatched", buttons=("Delivery updates",))
        result[shipment.state] += 1
        session.commit()
    return result
