"""Duplicate order detection. Suspected duplicates are flagged for a human, never deleted."""
import re
from datetime import timedelta
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Order, OrderItem, Store
from app.services.orders import transition

ADDRESS_SIMILARITY = 0.85


def same_address(a: str, b: str) -> bool:
    """Same digits (house/street numbers) and very similar words. Not exact text equality."""
    a, b = a.lower(), b.lower()
    if re.findall(r"\d", a) != re.findall(r"\d", b):
        return False
    words_a, words_b = re.sub(r"[^a-z]", "", a), re.sub(r"[^a-z]", "", b)
    return SequenceMatcher(None, words_a, words_b).ratio() >= ADDRESS_SIMILARITY


def item_signature(session: Session, order_id: int) -> frozenset[tuple[int, int]]:
    rows = session.execute(
        select(OrderItem.variant_id, OrderItem.quantity).where(OrderItem.order_id == order_id)
    ).all()
    return frozenset((variant_id, qty) for variant_id, qty in rows)


def find_duplicate(session: Session, store: Store, order: Order) -> Order | None:
    """An earlier order of the same customer, with the same items and address, recently."""
    cutoff = order.created_at - timedelta(minutes=store.duplicate_window_minutes)
    candidates = session.scalars(
        select(Order)
        .where(
            Order.store_id == store.id,
            Order.customer_id == order.customer_id,
            Order.id < order.id,
            Order.status != "Cancelled",
            Order.created_at >= cutoff,
        )
        .order_by(Order.id.desc())
    )
    mine = item_signature(session, order.id)
    for earlier in candidates:
        if item_signature(session, earlier.id) == mine and same_address(
            earlier.shipping_address, order.shipping_address
        ):
            return earlier
    return None


def flag_if_duplicate(session: Session, store: Store, order: Order) -> Order | None:
    original = find_duplicate(session, store, order)
    if original is not None:
        order.duplicate_of = original.id
        order.needs_attention = True
        transition(session, order, "Pending", "system", f"suspected duplicate of order #{original.id}")
    return original