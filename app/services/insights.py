"""Simple, explainable rules over this store's own orders. The weights are a first guess."""
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.tables import Customer, Order
from app.services.orders import order_total

HIGH_COD = 10000


def city_report(session: Session, store_id: int) -> list[dict]:
    """Return rate per city, from parcels that have finished (Delivered or Returned)."""
    rows = session.execute(
        select(func.lower(func.trim(Order.city)), Order.status, func.count(Order.id))
        .where(Order.store_id == store_id, Order.status.in_(("Delivered", "Returned")))
        .group_by(func.lower(func.trim(Order.city)), Order.status)
    ).all()
    cities: dict[str, dict] = {}
    for city, status, count in rows:
        row = cities.setdefault(city or "unknown", {"city": (city or "unknown").title(), "delivered": 0, "returned": 0})
        row[status.lower()] += count
    for row in cities.values():
        row["return_rate"] = round(100 * row["returned"] / (row["delivered"] + row["returned"]))
    return sorted(cities.values(), key=lambda r: -r["return_rate"])


def return_risk(session: Session, order: Order) -> dict:
    past = dict(session.execute(
        select(Order.status, func.count(Order.id))
        .where(Order.store_id == order.store_id, Order.customer_id == order.customer_id, Order.id < order.id)
        .group_by(Order.status)
    ).all())
    score, reasons = 0, []
    if n := past.get("Returned", 0):
        score += min(40 * n, 70)
        reasons.append(f"{n} earlier parcel(s) returned")
    if n := past.get("Cancelled", 0):
        score += min(15 * n, 30)
        reasons.append(f"{n} earlier order(s) cancelled")
    if n := past.get("Delivered", 0):
        score -= 20
        reasons.append(f"{n} earlier parcel(s) delivered")
    city = (order.city or "").strip().title()
    for row in city_report(session, order.store_id):
        if row["city"] == city and row["delivered"] + row["returned"] >= 5 and row["return_rate"] > 30:
            score += 20
            reasons.append(f"{city} return rate is {row['return_rate']}%")
    if order_total(session, order) > HIGH_COD:
        score += 10
        reasons.append("High COD amount")
    score = max(0, min(score, 100))
    return {"score": score, "level": "high" if score >= 60 else "medium" if score >= 30 else "low", "reasons": reasons}


def bulk_alerts(session: Session, store_id: int) -> list[dict]:
    """Last 24h: one phone with 3+ orders, or one address used by 2+ phones."""
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    rows = session.execute(
        select(Order.id, Order.shipping_address, Customer.phone)
        .join(Customer, Customer.id == Order.customer_id)
        .where(Order.store_id == store_id, Order.created_at >= since, Order.status != "Cancelled")
    ).all()
    phones, addresses = {}, {}
    for order_id, address, phone in rows:
        phones.setdefault(phone, []).append(order_id)
        key = " ".join(re.findall(r"\w+", address.lower()))
        addresses.setdefault(key, {}).setdefault(phone, []).append(order_id)
    alerts = [{"reason": f"{len(ids)} orders from {phone}", "order_ids": ids}
              for phone, ids in phones.items() if len(ids) >= 3]
    alerts += [{"reason": f"Same address used by {len(users)} phone numbers",
                "order_ids": sorted(i for ids in users.values() for i in ids)}
               for users in addresses.values() if len(users) >= 2]
    return alerts