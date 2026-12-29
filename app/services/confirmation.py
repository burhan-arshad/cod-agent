import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Customer, Order, OrderItem, Product, Store, Variant
from app.services.llm import LLMClient
from app.services.messaging import Messenger
from app.services.phone import normalize_phone
from app.services.orders import transition
from app.services.templates import text as t
from app.services.understanding import safe_reply, understand
from app.services.stock import InsufficientStock
from app.services.outbox import deliver
from app.services.orders import order_total

# Keywords for the rules. English and Roman Urdu are both recognised for every store.
DIGIT_INTENT = {"1": "confirm", "2": "change", "3": "cancel"}
CANCEL_WORDS = {"cancel", "cancelled"}
NEGATION_WORDS = {"nahi", "nahin", "nai", "no", "na"}
CHANGE_WORDS = {"change", "badlo", "address", "size"}
CONFIRM_WORDS = {"confirm", "confirmed", "haan", "han", "yes", "ji", "ok", "okay"}
FILLER_WORDS = {
    "bhai", "bilkul", "please", "plz", "sir", "g", "hai", "kar", "karo", "karein", "karen",
    "kardo", "kardein", "do", "dein", "de", "order", "mera", "my", "it", "the", "this", "isko", "ye", "yeh",
}

MIN_CONFIDENCE = 0.8
MAX_BOT_TURNS = 3


def parse_intent(message: str) -> str | None:
    """Rules decide only when the message is unambiguous. Anything else returns None (LLM)."""
    words = re.findall(r"\w+", message.lower())
    if len(words) == 1 and words[0] in DIGIT_INTENT:
        return DIGIT_INTENT[words[0]]
    if "?" in message or "\u061f" in message:
        return None  # a question is never a confirm or cancel
    found = set(words)
    negated = bool(found & NEGATION_WORDS)
    if found & CANCEL_WORDS:
        # "cancel nahi karna", "cancel mat karna" must not cancel.
        return "cancel" if found <= CANCEL_WORDS | FILLER_WORDS else None
    if negated:
        # Only a short pure refusal ("nahi", "ji nahi", "nahi confirm nahi") is a cancel.
        return "cancel" if found <= NEGATION_WORDS | CONFIRM_WORDS | FILLER_WORDS else None
    if found & CHANGE_WORDS:
        return "change"
    if found & CONFIRM_WORDS and found <= CONFIRM_WORDS | FILLER_WORDS:
        return "confirm"
    return None

def _order_rows(session: Session, order: Order):
    return session.execute(
        select(Product.name, Variant.label, OrderItem.quantity, OrderItem.unit_price)
        .join(Variant, OrderItem.variant_id == Variant.id)
        .join(Product, Variant.product_id == Product.id)
        .where(OrderItem.order_id == order.id)
    ).all()


def build_summary(session: Session, store: Store, order: Order) -> str:
    rows = _order_rows(session, order)
    lines = [
        t(store, "line", product=name, label=label, qty=qty, currency=store.currency, amount=qty * price)
        for name, label, qty, price in rows
    ]
    total = sum(qty * price for _, _, qty, price in rows)
    customer = session.get(Customer, order.customer_id)
    return "\n".join(
        [
            t(store, "greeting", name=customer.name, order_id=order.id),
            *lines,
            t(store, "total", currency=store.currency, total=total),
            t(store, "address", address=order.shipping_address),
            "",
            t(store, "options"),
        ]
    )


def _clean_param(value: str) -> str:
    """WhatsApp template values may not contain new lines, tabs or long runs of spaces, or be empty."""
    return re.sub(r"\s+", " ", value).strip()[:900] or "-"


def build_template_params(session: Session, store: Store, order: Order) -> list[str]:
    """Values for the approved template: {{1}} name, {{2}} order id, {{3}} items, {{4}} total, {{5}} address."""
    rows = _order_rows(session, order)
    items = "; ".join(f"{name} ({label}) x {qty}" for name, label, qty, _ in rows)
    total = sum(qty * price for _, _, qty, price in rows)
    customer = session.get(Customer, order.customer_id)
    return [
        _clean_param(customer.name),
        str(order.id),
        _clean_param(items),
        f"{store.currency} {total}",
        _clean_param(order.shipping_address),
    ]


def start_confirmation(session: Session, order: Order, messenger: Messenger) -> str:
    transition(session, order, "Confirming", "bot", "confirmation message sent")  # may raise InvalidTransition
    store = session.get(Store, order.store_id)
    deliver(session, store, order, messenger, build_summary(session, store, order),
            store.confirmation_template, build_template_params(session, store, order))
    return deliver(session, store, order, messenger, build_summary(session, store, order),
                   store.confirmation_template, build_template_params(session, store, order),
                   buttons=("Confirm", "Cancel"))

    
def _apply_intent(
    session: Session, store: Store, order: Order, intent: str, phone: str, messenger: Messenger, message: str
) -> Order:
    if intent == "cancel":
        transition(session, order, "Cancelled", "customer", "customer replied cancel")
        messenger.send_text(phone, t(store, "cancelled", order_id=order.id))
    elif intent == "change":
        order.needs_attention = True
        order.customer_note = message[:300]
        messenger.send_text(phone, t(store, "change_ack"))
    elif order.needs_attention:
        # A human owns this order (suspicious or change request): text cannot confirm it.
        messenger.send_text(phone, t(store, "call_ack"))
    elif order.status == "Pending":
        transition(session, order, "Confirming", "customer", "suspicious order, customer replied yes, call needed")
        order.needs_attention = True
        messenger.send_text(phone, t(store, "call_ack"))
    else:
        try:
            transition(session, order, "Confirmed", "customer", "customer confirmed by message")
        except InsufficientStock:
            order.needs_attention = True
            order.customer_note = "Customer confirmed but stock is short"
            messenger.send_text(phone, t(store, "handoff"))
            return order
        messenger.send_text(phone, t(store, "confirmed", order_id=order.id))
    return order


def _handle_unclear(
    session: Session, store: Store, order: Order, phone: str, message: str,
    messenger: Messenger, llm: LLMClient | None,
) -> Order:
    if order.needs_attention:
        return order  # a human owns this order now, the bot stays quiet
    order.bot_turns += 1
    if order.bot_turns > MAX_BOT_TURNS:
        order.needs_attention = True
        order.customer_note = message[:300]
        messenger.send_text(phone, t(store, "handoff"))
        return order

    can_ask_llm = llm is not None and message.strip() != "" 
    result = understand(llm, store, build_summary(session, store, order), message) if can_ask_llm else None
    if result is None or result.intent == "other":
        messenger.send_text(phone, t(store, "help"))
        return order
    if result.intent == "question":
        reply = safe_reply(result.reply)
        if reply is None:
            messenger.send_text(phone, t(store, "help"))
        else:
            messenger.send_text(phone, reply + "\n\n" + t(store, "question_footer"))
        return order
    if result.intent in ("confirm", "cancel") and result.confidence < MIN_CONFIDENCE:
        messenger.send_text(phone, t(store, "help"))
        return order
    return _apply_intent(session, store, order, result.intent, phone, messenger, message)


def handle_reply(
    session: Session, store: Store, phone: str, message: str, messenger: Messenger,
    llm: LLMClient | None = None,
) -> Order | None:
    try:
        phone = normalize_phone(phone, store.default_country)
    except ValueError:
        return None
    customer = session.scalar(
        select(Customer).where(Customer.store_id == store.id, Customer.phone == phone)
    )
    if customer is None:
        return None
    order = session.scalar(
        select(Order)
        .where(
            Order.store_id == store.id,
            Order.customer_id == customer.id,
            Order.status.in_(["Confirming", "Pending"]),
        )
        .order_by((Order.status == "Confirming").desc(), Order.id.desc())
    )
    if order is None:
        return None

    intent = parse_intent(message)  # cheap rules first, the LLM only for what rules cannot read
    if intent is None:
        return _handle_unclear(session, store, order, phone, message, messenger, llm)
    return _apply_intent(session, store, order, intent, phone, messenger, message)