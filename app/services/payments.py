"""Match the courier's COD payments to delivered orders."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Order
from app.services.orders import order_total


def record_payments(session: Session, store_id: int, text: str) -> dict:
    """One 'tracking,amount' per line. Lines that cannot be used are returned, not guessed."""
    saved, problems = 0, []
    for line in text.splitlines():
        if not line.strip():
            continue
        tracking, _, amount = (part.strip() for part in line.partition(","))
        order = session.scalar(select(Order).where(Order.store_id == store_id, Order.tracking_number == tracking))
        if not amount.isdigit():
            problems.append(f"{line.strip()}: amount must be a whole number")
        elif order is None:
            problems.append(f"{tracking}: no order with this tracking number")
        elif order.status != "Delivered":
            problems.append(f"{tracking}: order is {order.status}, not Delivered")
        else:
            order.cod_received = int(amount)  # pasting the same line again changes nothing
            saved += 1
    session.commit()
    return {"saved": saved, "problems": problems}


def reconciliation(session: Session, store_id: int) -> dict:
    orders = session.scalars(
        select(Order).where(Order.store_id == store_id, Order.status == "Delivered").order_by(Order.id)
    ).all()
    expected, received, open_rows = 0, 0, []
    for order in orders:
        total = order_total(session, order)
        expected += total
        received += order.cod_received or 0
        if order.cod_received != total:
            open_rows.append({"order_id": order.id, "tracking": order.tracking_number,
                              "expected": total, "received": order.cod_received})
    return {"expected": expected, "received": received, "open": open_rows}