"""Order workflow helpers used by the bot and by the human call queue."""
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
import os
from datetime import datetime, timedelta, timezone

from app.models.tables import Customer, Order, OrderItem, Product, StatusHistory, Variant
from app.services.status_machine import change_status
from app.services.stock import InsufficientStock, release_stock, reserve_stock

CALL_RESULTS = ("confirmed", "cancelled", "no_answer")


def transition(session: Session, order: Order, new_status: str, actor: str, reason: str = "") -> None:
    """Change status through the status machine, move stock, AND write a history row."""
    old_status = order.status
    change_status(order, new_status)  # raises InvalidTransition, so nothing below runs
    try:
        if new_status == "Confirmed":
            reserve_stock(session, order)
        elif new_status in ("Cancelled", "Returned"):
            release_stock(session, order)
    except InsufficientStock:
        order.status = old_status  # confirming failed, the order stays where it was
        raise
    if new_status in ("Cancelled", "Delivered", "Returned"):
        order.needs_attention = False
    session.add(
        StatusHistory(
            order_id=order.id,
            from_status=old_status,
            to_status=new_status,
            actor=actor,
            reason=reason[:200],
        )
    )

def order_lines(session: Session, order: Order) -> list[dict]:
    rows = session.execute(
        select(Product.name, Variant.label, OrderItem.quantity, OrderItem.unit_price)
        .join(Variant, OrderItem.variant_id == Variant.id)
        .join(Product, Variant.product_id == Product.id)
        .where(OrderItem.order_id == order.id)
    ).all()
    return [
        {"product": name, "label": label, "quantity": qty, "unit_price": price}
        for name, label, qty, price in rows
    ]

def order_total(session: Session, order: Order) -> int:
    """The COD amount. Old rows without one fall back to the sum of the items."""
    if order.cod_amount is not None:
        return order.cod_amount
    return sum(line["quantity"] * line["unit_price"] for line in order_lines(session, order))

def call_queue(session: Session, store_id: int) -> list[Order]:
    """Orders a human must call: flagged by the bot, or suspicious (Pending). Oldest first."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=float(os.getenv("NO_REPLY_HOURS", "3")))
    silent = select(StatusHistory.order_id).where(
        StatusHistory.to_status == "Confirming", StatusHistory.created_at <= cutoff)
    return list(
        session.scalars(
            select(Order)
            .where(
                Order.store_id == store_id,
                Order.status.in_(["Confirming", "Pending"]),
                or_(Order.needs_attention.is_(True), Order.status == "Pending", Order.id.in_(silent)),
            )
            .order_by(Order.id)
        )
    )


def record_call_result(
    session: Session,
    order: Order,
    result: str,
    actor: str,
    new_address: str | None = None,
    note: str | None = None,
) -> None:
    if result not in CALL_RESULTS:
        raise ValueError(f"Unknown call result: {result}")
    if order.status not in ("Confirming", "Pending"):
        raise ValueError("Order is not waiting for verification")

    who = f"human:{actor}"
    if note:
        order.customer_note = note[:300]

    if result == "confirmed":
        if new_address:
            order.shipping_address = new_address[:255]
        if order.status == "Pending":  # a call connected, so it can re-enter the normal flow
            transition(session, order, "Confirming", who, "call connected")
        transition(session, order, "Confirmed", who, "verified by call")
        order.needs_attention = False
    elif result == "cancelled":
        transition(session, order, "Cancelled", who, "customer cancelled on call")
        order.needs_attention = False
    else:  # no_answer
        order.call_attempts += 1
        if order.status == "Confirming":
            transition(session, order, "Pending", who, f"no answer (attempt {order.call_attempts})")
        order.needs_attention = True