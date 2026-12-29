"""Turning an order from any source (Shopify, the WhatsApp agent) into rows in our database."""
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Customer, Order, OrderItem, Product, Store, Variant
from app.services.duplicates import flag_if_duplicate
from app.services.phone import normalize_phone
from app.services.orders import transition


@dataclass(frozen=True)
class OrderLine:
    variant_id: int  # OUR variant id
    quantity: int
    unit_price: int


def _existing(session: Session, store: Store, source: str, external_id: str) -> Order | None:
    return session.scalar(
        select(Order).where(
            Order.store_id == store.id, Order.source == source, Order.external_id == external_id
        )
    )


def create_order(
    session: Session, store: Store, *, source: str, external_id: str, customer_name: str,
    raw_phone: str | None, address: str, lines: list[OrderLine],    city: str | None = None, cod_amount: int | None = None, address_problem: str | None = None,
) -> tuple[Order, bool]:
    """The one place where an order is created, whatever its source. Safe to call twice."""
    existing = _existing(session, store, source, external_id)
    if existing:
        return existing, False

    if not raw_phone:
        raise ValueError("Order has no phone number")
    phone = normalize_phone(raw_phone, store.default_country)

    # Merge lines of the same variant: quantity adds up, one row per variant.
    merged: dict[int, dict] = {}
    for line in lines:
        entry = merged.setdefault(line.variant_id, {"quantity": 0, "unit_price": line.unit_price})
        entry["quantity"] += line.quantity
    if not merged:
        raise ValueError("Order has no items")

    customer = session.scalar(
        select(Customer).where(Customer.store_id == store.id, Customer.phone == phone)
    )
    if customer is None:
        customer = Customer(store_id=store.id, name=customer_name or "Customer", phone=phone)
        session.add(customer)
        session.flush()

    order = Order(
        store_id=store.id,
        customer_id=customer.id,
        source=source,
        external_id=external_id,
        shipping_address=address,
        city=city,
        cod_amount=cod_amount if cod_amount is not None
        else sum(line.quantity * line.unit_price for line in lines) + (store.delivery_charge or 0),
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
    if address_problem is None and len(address.strip()) < 10:
        address_problem = "address is too short"
    if address_problem and order.status == "New":
        order.needs_attention = True
        transition(session, order, "Pending", "system", address_problem)  # no auto confirmation
    return order, True


# ---------- Shopify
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
    existing = _existing(session, store, "shopify", external_id)
    if existing:
        return existing, False

    lines = []
    for line in payload.get("line_items", []):
        if line.get("variant_id") is None:  # "== None" would match variants without a Shopify id
            raise ValueError("Line item has no variant_id")
        # A store can only use its own variants (tenant isolation).
        variant = session.scalar(
            select(Variant)
            .join(Product, Variant.product_id == Product.id)
            .where(Variant.shopify_variant_id == line["variant_id"], Product.store_id == store.id)
        )
        if variant is None:
            raise ValueError(f"Unknown variant: {line['variant_id']}")
        lines.append(OrderLine(variant.id, line["quantity"], int(Decimal(line["price"]))))

    shipping = payload.get("shipping_address") or {}
    # Shopify's amount already includes delivery and discounts.
    due = payload.get("total_outstanding") or payload.get("total_price")
    city = (shipping.get("city") or "").strip()[:60] or None
    return create_order(
        session, store, city=city, cod_amount=int(Decimal(due)) if due is not None else None,
        address_problem=None if city else "city is missing", source="shopify", external_id=external_id,
        customer_name=shipping.get("name") or "Customer", raw_phone=_pick_phone(payload),
        address=_build_address(shipping), lines=lines,
    )


# ---------- WhatsApp agent
def import_agent_order(
    session: Session, store: Store, *, external_id: str, customer_name: str, phone: str,
    address: str, items: list[tuple[int, int]],city: str | None = None
) -> tuple[Order, bool]:
    """Save an order collected by the WhatsApp agent. Items are (our variant id, quantity)."""
    existing = _existing(session, store, "whatsapp", external_id)
    if existing:
        return existing, False

    lines = []
    for variant_id, quantity in items:
        variant = session.scalar(
            select(Variant)
            .join(Product, Variant.product_id == Product.id)
            .where(Variant.id == variant_id, Product.store_id == store.id)
        )
        if variant is None:
            raise ValueError(f"Unknown variant: {variant_id}")
        if variant.price is None:
            # The price always comes from OUR catalog, never from the agent.
            raise ValueError(f"Variant {variant_id} ({variant.label}) has no price yet")
        lines.append(OrderLine(variant.id, quantity, variant.price))

    return create_order(
        session, store, source="whatsapp", external_id=external_id, customer_name=customer_name,
        raw_phone=phone, address=address, lines=lines,city=city
    )