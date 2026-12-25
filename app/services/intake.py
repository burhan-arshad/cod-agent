from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Customer, Order, OrderItem, Product, Store, Variant
from app.services.phone import normalize_phone
from app.services.duplicates import flag_if_duplicate


def _pick_phone(payload: dict) -> str | None:
    shipping = payload.get("shipping_address") or {}
    customer = payload.get("customer") or {}
    return payload.get("phone") or shipping.get("phone") or customer.get("phone")


def _build_address(shipping: dict) -> str:
    parts = [shipping.get("address1"), shipping.get("address2"), shipping.get("city")]
    return ", ".join(p for p in parts if p)


def intake_shopify_order(session: Session, store: Store, payload: dict) -> tuple[Order, bool]:
    """Save a Shopify order for one store. Returns (order, created). Safe to call twice."""
    external_id = str(payload["id"])

    existing = session.scalar(
        select(Order).where(
            Order.store_id == store.id, Order.source == "shopify", Order.external_id == external_id
        )
    )
    if existing:
        return existing, False

    raw_phone = _pick_phone(payload)
    if not raw_phone:
        raise ValueError("Order has no phone number")
    phone = normalize_phone(raw_phone, store.default_country)

    shipping = payload.get("shipping_address") or {}
    customer = session.scalar(
        select(Customer).where(Customer.store_id == store.id, Customer.phone == phone)
    )
    if customer is None:
        customer = Customer(store_id=store.id, name=shipping.get("name") or "Customer", phone=phone)
        session.add(customer)
        session.flush()

    # Merge lines of the same variant: quantity adds up, one row per variant.
    merged: dict[int, dict] = {}
    for line in payload.get("line_items", []):
        # A store can only use its own variants (tenant isolation).
        variant = session.scalar(
            select(Variant)
            .join(Product, Variant.product_id == Product.id)
            .where(Variant.shopify_variant_id == line["variant_id"], Product.store_id == store.id)
        )
        if variant is None:
            raise ValueError(f"Unknown variant: {line['variant_id']}")
        entry = merged.setdefault(
            variant.id, {"quantity": 0, "unit_price": int(Decimal(line["price"]))}
        )
        entry["quantity"] += line["quantity"]

    if not merged:
        raise ValueError("Order has no items")

    order = Order(
        store_id=store.id,
        customer_id=customer.id,
        source="shopify",
        external_id=external_id,
        shipping_address=_build_address(shipping),
    )
    session.add(order)
    session.flush()

    for variant_id, entry in merged.items():
        session.add(
            OrderItem(
                order_id=order.id,
                variant_id=variant_id,
                quantity=entry["quantity"],
                unit_price=entry["unit_price"],
            )
        )
    session.flush()
    flag_if_duplicate(session, store, order)
    return order, True