"""Build an order from WhatsApp text: collect what is missing, then ask for confirmation."""
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.intake import import_agent_order
from app.models.tables import ChatDraft, Customer, Message, Order, Product, Store, Variant
from app.services.confirmation import build_summary, handle_reply, start_confirmation
from app.services.outbox import LoggingMessenger, deliver
from app.services.phone import normalize_phone
from app.services.templates import text
from app.services.understanding import extract_order
from app.services.tracking import answer_status
from app.services.followup import save_preference

REQUIRED = ("variant_id", "name", "city", "address")  # asked in this order
MAX_TURNS = 6
SITE_BUTTON_TEXT = "send my order details"


def handle_incoming(session: Session, store: Store, phone: str, message: str, messenger, llm=None) -> Order | None:
    """An open order gets the reply bot; otherwise the message may be a new order."""
    replies = LoggingMessenger(messenger, session, store.id)
    try:
        full = normalize_phone(phone, store.default_country)
    except ValueError:
        full = None
    if full:
        handled = (answer_status(session, store, full, message, replies)
                   or _send_details(session, store, full, message, messenger))
        if handled is not None:
            return handled
    order = handle_reply(session, store, phone, message, replies, llm)
    if order is None and full:
        order = save_preference(session, store, full, message, replies)
    if order is not None or llm is None or not message.strip():
        return order
    try:
        phone = normalize_phone(phone, store.default_country)
    except ValueError:
        return None
    return _collect(session, store, phone, message, messenger, replies, llm)

def _send_details(session, store, phone, message, messenger) -> Order | None:
    """The "confirm on WhatsApp" button on the site: show the order with Confirm / Cancel."""
    if " ".join(message.lower().split()).strip(" .!") != SITE_BUTTON_TEXT:
        return None
    order = session.scalar(
        select(Order).join(Customer, Customer.id == Order.customer_id)
        .where(Order.store_id == store.id, Customer.phone == phone, Order.status == "Confirming",
               Order.needs_attention.is_(False))
        .order_by(Order.id.desc())
    )
    if order is None:
        return None
    session.flush()  # so the incoming message counts for the 24h window
    for waiting in session.scalars(select(Message).where(Message.order_id == order.id, Message.status == "manual")):
        waiting.status = "manual_sent"  # no need to send it by hand any more
    deliver(session, store, order, messenger, build_summary(session, store, order), None, [],
            buttons=("Confirm", "Cancel"))
    return order

def _catalog(session: Session, store: Store) -> dict[int, str]:
    rows = session.execute(
        select(Variant.id, Product.name, Variant.label, Variant.price)
        .join(Product, Variant.product_id == Product.id)
        .where(Product.store_id == store.id, Variant.price.is_not(None), Variant.stock > 0)
    ).all()
    return {vid: f"{name} ({label}) {store.currency} {price}" for vid, name, label, price in rows}


def _collect(session, store, phone, message, messenger, replies, llm) -> Order | None:
    draft = session.scalar(select(ChatDraft).where(ChatDraft.store_id == store.id, ChatDraft.phone == phone))
    now = datetime.now(timezone.utc)
    # A day-old draft starts again.
    if draft and draft.updated_at.replace(tzinfo=timezone.utc) < now - timedelta(hours=24):
        session.delete(draft)
        session.flush()
        draft = None
    if draft and draft.needs_human:
        return None

    catalog = _catalog(session, store)
    if not catalog:
        return None
    known = json.loads(draft.data) if draft else {}
    asked = next((f for f in REQUIRED if f not in known), None) if draft else None
    found = extract_order(llm, "; ".join(f"{i}: {d}" for i, d in catalog.items()), known, asked, message)
    if draft is None:
        if found is None or not found.is_order:
            return None  # not an order: stay silent
        draft = ChatDraft(store_id=store.id, phone=phone, data="{}", turns=0)
        session.add(draft)

    if found:
        if found.variant_id in catalog:  # only this store's catalog
            known["variant_id"] = found.variant_id
        if found.quantity and 1 <= found.quantity <= 20:
            known["quantity"] = found.quantity
        for field, shortest, longest in (("name", 2, 100), ("city", 2, 60), ("address", 10, 255)):
            value = (getattr(found, field) or "").strip()
            if shortest <= len(value) <= longest:
                known[field] = value
    draft.data = json.dumps(known, ensure_ascii=False)
    draft.turns += 1
    draft.updated_at = now

    missing = next((f for f in REQUIRED if f not in known), None)
    if missing:
        if draft.turns > MAX_TURNS:
            draft.needs_human = True
            replies.send_text(phone, text(store, "draft_handoff"))
        else:
            replies.send_text(phone, text(store, f"ask_{missing}", items="\n".join(catalog.values())))
        return None

    order, _ = import_agent_order(
        session, store, external_id=f"chat-{phone}-{int(now.timestamp() * 1000)}",
        customer_name=known["name"], phone=phone, address=known["address"], city=known["city"],
        items=[(known["variant_id"], known.get("quantity", 1))],
    )
    session.delete(draft)
    if order.status == "New":
        start_confirmation(session, order, messenger)  # summary with Confirm / Cancel
    else:
        replies.send_text(phone, text(store, "will_call"))
    return order