"""Stock is taken when an order is Confirmed and given back on Cancelled or Returned."""
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.tables import Order, OrderItem, Variant


class InsufficientStock(ValueError):
    pass


def _items(session: Session, order: Order) -> list[tuple[int, int]]:
    rows = session.execute(
        select(OrderItem.variant_id, OrderItem.quantity).where(OrderItem.order_id == order.id)
    ).all()
    return [(variant_id, qty) for variant_id, qty in rows]


def reserve_stock(session: Session, order: Order) -> None:
    if order.stock_reserved:
        return  # already taken, never take twice
    items = _items(session, order)

    # 1) Check everything first, so a half-reserved order can never happen.
    short = []
    for variant_id, qty in items:
        variant = session.get(Variant, variant_id)
        if variant.stock < qty:
            short.append(f"{variant.label}: need {qty}, have {variant.stock}")
    if short:
        raise InsufficientStock("Not enough stock: " + "; ".join(short))

    # 2) Take it. The WHERE stock >= qty makes the database refuse to go below zero.
    # (Two requests at the same instant is a known limit of SQLite; PostgreSQL row locks fix it.)
    for variant_id, qty in items:
        result = session.execute(
            update(Variant)
            .where(Variant.id == variant_id, Variant.stock >= qty)
            .values(stock=Variant.stock - qty)
            .execution_options(synchronize_session="fetch")
        )
        if result.rowcount != 1:
            raise InsufficientStock("Stock changed while confirming, please try again")
    order.stock_reserved = True


def release_stock(session: Session, order: Order) -> None:
    if not order.stock_reserved:
        return  # nothing was taken, so nothing to give back
    for variant_id, qty in _items(session, order):
        session.execute(
            update(Variant)
            .where(Variant.id == variant_id)
            .values(stock=Variant.stock + qty)
            .execution_options(synchronize_session="fetch")
        )
    order.stock_reserved = False