
"""Admin API: store onboarding, catalog, human call queue. Protected by ADMIN_API_KEY.
(Real per-store user logins come later.)"""
import hmac
import os
from typing import Literal

from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from app.services.rate_limit import admin_limiter, client_ip
from sqlalchemy import func, or_, select
from app.models.tables import Customer, Order, OrderItem, Product, StatusHistory, Store, Variant
from app.services.status_machine import ALLOWED, InvalidTransition

from app.db import get_session
from app.services.templates import TEXTS
from app.services.orders import call_queue, order_lines, record_call_result, transition

from app.services import whatsapp as wa
from app.services.confirmation import start_confirmation
from app.services.messaging import MessengerError

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from app.services.reminders import run_reminders, validate_timezone
from app.services.agent_keys import hash_agent_key, new_agent_key
from app.services.orders import order_total

def require_admin(request: Request, x_admin_key: str = Header(default=""), authorization: str = Header(default=""),
                  session: Session = Depends(get_session)):
    """Platform admin (key) may do everything; an owner (token) only reaches their own stores."""
    request.state.account = None
    if authorization.startswith("Bearer "):
        account = account_for(session, authorization[7:])
        if account is None or account.suspended:
            raise HTTPException(status_code=401, detail="Please sign in again")
        params = request.path_params
        open_route = request.url.path == "/stores"
        if not open_route and (not params or not owns(session, account, params)):
            raise HTTPException(status_code=404, detail="Not found")
        request.state.account = account
        return
    ip = client_ip(request)
    wait = admin_limiter.blocked_for(ip)
    if wait:
        raise HTTPException(status_code=429, detail="Too many wrong keys. Try again later.",
                            headers={"Retry-After": str(wait)})
    expected = os.getenv("ADMIN_API_KEY", "")
    if not expected or not hmac.compare_digest(x_admin_key.encode(), expected.encode()):
        admin_limiter.record_failure(ip)
        raise HTTPException(status_code=401, detail="Invalid admin key")
    admin_limiter.reset(ip)


from app.services.accounts import account_for, owns

router = APIRouter(dependencies=[Depends(require_admin)])


class StoreIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    business_description: str = Field(default="an online store", max_length=200)
    default_country: str = Field(default="PK", pattern=r"^[A-Za-z]{2}$")
    reply_language: str = "english"
    currency: str = Field(default="PKR", min_length=3, max_length=5)
    duplicate_window_minutes: int = Field(default=30, ge=1, le=1440)
    timezone_name: str = "UTC"
    shopify_domain: str | None = Field(default=None, max_length=100)
    shopify_webhook_secret: str | None = Field(default=None, max_length=100)
    delivery_charge: int = Field(default=0, ge=0, le=100000)

    @field_validator("timezone_name")
    @classmethod
    def timezone_must_exist(cls, value: str) -> str:
        return validate_timezone(value)

    @field_validator("reply_language")
    @classmethod
    def language_must_exist(cls, value: str) -> str:
        if value not in TEXTS:
            raise ValueError(f"Unsupported language. Choose one of: {', '.join(TEXTS)}")
        return value

    @field_validator("shopify_domain", "shopify_webhook_secret")
    @classmethod
    def blank_is_none(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


class VariantIn(BaseModel):
    label: str = Field(min_length=1, max_length=60)
    stock: int = Field(default=0, ge=0)
    price: int | None = Field(default=None, ge=0, le=10_000_000)
    shopify_variant_id: int | None = None


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    variants: list[VariantIn] = Field(min_length=1)

class WhatsAppConfigIn(BaseModel):
    phone_number_id: str = Field(min_length=3, max_length=40, pattern=r"^\d+$")
    access_token: str = Field(min_length=10, max_length=500)
    confirmation_template: str | None = Field(default=None, max_length=100, pattern=r"^[a-z0-9_]+$")
    template_language: str = Field(default="en", max_length=10)


class ReminderConfigIn(BaseModel):
    reminder_template: str | None = Field(default=None, max_length=100, pattern=r"^[a-z0-9_]+$")
    reminder_hour: int = Field(default=9, ge=0, le=23)
    timezone_name: str

    @field_validator("timezone_name")
    @classmethod
    def timezone_must_exist(cls, value: str) -> str:
        return validate_timezone(value)
class StatusChangeIn(BaseModel):
    status: Literal["Packed", "Dispatched", "Delivered", "Returned", "Cancelled"]
    expected_delivery_date: date | None = None
    actor: str = Field(min_length=1, max_length=40)
    reason: str | None = Field(default=None, max_length=150)
    tracking_number: str | None = Field(default=None, max_length=50)


class StockIn(BaseModel):
    stock: int = Field(ge=0, le=1_000_000)

class PriceIn(BaseModel):
    price: int = Field(ge=0, le=10_000_000)
class CallResultIn(BaseModel):
    result: Literal["confirmed", "cancelled", "no_answer"]
    actor: str = Field(min_length=1, max_length=40)
    new_address: str | None = Field(default=None, max_length=255)
    note: str | None = Field(default=None, max_length=300)


@router.get("/stores")
def list_stores(request: Request, session: Session = Depends(get_session)):
    query = select(Store).order_by(Store.id)
    if request.state.account is not None:
        query = query.where(Store.owner_id == request.state.account.id)
    stores = session.scalars(query)
    return [{"id": s.id, "name": s.name, "currency": s.currency} for s in stores]

@router.post("/stores", status_code=201)
def create_store(data: StoreIn, request: Request, session: Session = Depends(get_session)):
    store = Store(**data.model_dump() | {"default_country": data.default_country.upper()})
    if request.state.account is not None:
        store.owner_id = request.state.account.id
    session.add(store)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="This Shopify domain is already registered")
    return {"id": store.id}


def _get_or_404(session: Session, model, row_id: int):
    row = session.get(model, row_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"{model.__name__} not found")
    return row


STORE_FIELDS = (
    "id", "name", "business_description", "default_country", "reply_language", "currency",
    "duplicate_window_minutes", "timezone_name", "shopify_domain", "whatsapp_phone_number_id",
    "confirmation_template", "template_language", "reminder_template", "reminder_hour","delivery_charge"
)


@router.get("/stores/{store_id}")
def get_store(store_id: int, session: Session = Depends(get_session)):
    """All settings, but never a secret: only whether each one is set."""
    store = _get_or_404(session, Store, store_id)
    return {field: getattr(store, field) for field in STORE_FIELDS} | {
        "has_shopify_secret": bool(store.shopify_webhook_secret),
        "has_whatsapp_token": bool(store.whatsapp_access_token),
        "has_agent_key": bool(store.agent_key_hash),
    }


@router.put("/stores/{store_id}")
def update_store(store_id: int, data: StoreIn, session: Session = Depends(get_session)):
    """Send the whole form. An empty webhook secret keeps the saved one."""
    store = _get_or_404(session, Store, store_id)
    values = data.model_dump() | {"default_country": data.default_country.upper()}
    if values["shopify_webhook_secret"] is None:
        del values["shopify_webhook_secret"]
    for field, value in values.items():
        setattr(store, field, value)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="This Shopify domain is already registered")
    return {"id": store.id}


@router.get("/orders/{order_id}")
def get_order(order_id: int, session: Session = Depends(get_session)):
    order = _get_or_404(session, Order, order_id)
    customer = session.get(Customer, order.customer_id)
    lines = order_lines(session, order)
    fields = (
        "id", "store_id", "status", "source", "external_id", "shipping_address", "needs_attention",
        "bot_turns", "customer_note", "call_attempts", "duplicate_of", "stock_reserved",
        "tracking_number", "expected_delivery_date", "reminder_sent_at", "created_at","city",  "delivery_preference"
    )
    return {field: getattr(order, field) for field in fields} | {
        "customer_name": customer.name, "phone": customer.phone, "items": lines,
        "total": order_total(session, order),
    }

@router.post("/stores/{store_id}/products", status_code=201)
def add_product(store_id: int, data: ProductIn, session: Session = Depends(get_session)):
    if session.get(Store, store_id) is None:
        raise HTTPException(status_code=404, detail="Store not found")
    product = Product(store_id=store_id, name=data.name)
    session.add(product)
    session.flush()
    variants = [Variant(product_id=product.id, **v.model_dump()) for v in data.variants]
    session.add_all(variants)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="A shopify_variant_id is already in use")
    return {"product_id": product.id, "variant_ids": [v.id for v in variants]}


@router.get("/stores/{store_id}/call-queue")
def get_call_queue(store_id: int, session: Session = Depends(get_session)):
    if session.get(Store, store_id) is None:
        raise HTTPException(status_code=404, detail="Store not found")
    result = []
    for order in call_queue(session, store_id):
        customer = session.get(Customer, order.customer_id)
        lines = order_lines(session, order)
        result.append(
            {
                "order_id": order.id,
                "status": order.status,
                "customer_name": customer.name,
                "phone": customer.phone,
                "address": order.shipping_address,
                "items": lines,
                "total": order_total(session, order),
                "customer_note": order.customer_note,
                "call_attempts": order.call_attempts,
                "duplicate_of": order.duplicate_of,
            }
        )
    return result


@router.post("/orders/{order_id}/call-result")
def post_call_result(order_id: int, data: CallResultIn, session: Session = Depends(get_session)):
    order = session.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    try:
        record_call_result(session, order, data.result, data.actor, data.new_address, data.note)
    except (ValueError, InvalidTransition) as e:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(e))
    session.commit()
    return {"status": order.status, "needs_attention": order.needs_attention}


@router.get("/orders/{order_id}/history")
def get_history(order_id: int, session: Session = Depends(get_session)):
    if session.get(Order, order_id) is None:
        raise HTTPException(status_code=404, detail="Order not found")
    rows = session.scalars(
        select(StatusHistory).where(StatusHistory.order_id == order_id).order_by(StatusHistory.id)
    )
    return [
        {
            "from": r.from_status,
            "to": r.to_status,
            "actor": r.actor,
            "reason": r.reason,
            "at": r.created_at.isoformat(),
        }
        for r in rows
    ]

@router.get("/stores/{store_id}/orders")
def list_orders(
    store_id: int,
    status: str | None = None,
    q: str | None = Query(default=None, max_length=50),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    if session.get(Store, store_id) is None:
        raise HTTPException(status_code=404, detail="Store not found")
    if status is not None and status not in ALLOWED:
        raise HTTPException(status_code=422, detail=f"Unknown status. Choose one of: {', '.join(ALLOWED)}")

    total = (
        select(func.coalesce(func.sum(OrderItem.quantity * OrderItem.unit_price), 0))
        .where(OrderItem.order_id == Order.id)
        .correlate(Order)
        .scalar_subquery()
    )
    stmt = (
        select(Order, Customer.name, Customer.phone, total)
        .join(Customer, Order.customer_id == Customer.id)
        .where(Order.store_id == store_id)
    )
    if status:
        stmt = stmt.where(Order.status == status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Customer.name.ilike(like), Customer.phone.like(like)))
    rows = session.execute(stmt.order_by(Order.id.desc()).limit(limit).offset(offset)).all()
    return [
        {
            "order_id": order.id,
            "status": order.status,
            "customer_name": name,
            "phone": phone,
            "total": int(amount if order.cod_amount is None else order.cod_amount),
            "source": order.source,
            "needs_attention": order.needs_attention,
            "duplicate_of": order.duplicate_of,
            "tracking_number": order.tracking_number,
            "expected_delivery_date": order.expected_delivery_date.isoformat() if order.expected_delivery_date else None,
            "reminder_sent": order.reminder_sent_at is not None,
            "created_at": order.created_at.isoformat(),
        }
        for order, name, phone, amount in rows
    ]


@router.post("/orders/{order_id}/status")
def change_order_status(order_id: int, data: StatusChangeIn, session: Session = Depends(get_session)):
    """Seller side of the lifecycle: Packed, Dispatched, Delivered, Returned, Cancelled."""
    order = session.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if data.tracking_number and data.status != "Dispatched":
        raise HTTPException(status_code=422, detail="tracking_number is only for Dispatched")
    if data.expected_delivery_date is not None:
        if data.status != "Dispatched":
            raise HTTPException(status_code=422, detail="expected_delivery_date is only for Dispatched")
        store = session.get(Store, order.store_id)
        store_today = datetime.now(timezone.utc).astimezone(ZoneInfo(store.timezone_name)).date()
        if data.expected_delivery_date < store_today:
            raise HTTPException(status_code=422, detail="expected_delivery_date is in the past")
    try:
        transition(session, order, data.status, f"human:{data.actor}", data.reason or "")
    except (InvalidTransition, ValueError) as e:  # InsufficientStock is a ValueError
        session.rollback()
        raise HTTPException(status_code=409, detail=str(e))
    if data.tracking_number:
        order.tracking_number = data.tracking_number
    if data.expected_delivery_date is not None:
        order.expected_delivery_date = data.expected_delivery_date
    session.commit()
    return {"status": order.status, "stock_reserved": order.stock_reserved}


@router.get("/stores/{store_id}/products")
def list_products(store_id: int, session: Session = Depends(get_session)):
    if session.get(Store, store_id) is None:
        raise HTTPException(status_code=404, detail="Store not found")
    products = session.scalars(select(Product).where(Product.store_id == store_id).order_by(Product.id))
    result = []
    for product in products:
        variants = session.scalars(select(Variant).where(Variant.product_id == product.id).order_by(Variant.id))
        result.append(
            {
                "product_id": product.id,
                "name": product.name,
                "variants": [{"variant_id": v.id, "label": v.label, "stock": v.stock, "price": v.price} for v in variants],
            }
        )
    return result


@router.post("/variants/{variant_id}/stock")
def set_stock(variant_id: int, data: StockIn, session: Session = Depends(get_session)):
    """Set the stock you physically have available (orders already confirmed are subtracted)."""
    variant = session.get(Variant, variant_id)
    if variant is None:
        raise HTTPException(status_code=404, detail="Variant not found")
    variant.stock = data.stock
    session.commit()
    return {"variant_id": variant.id, "stock": variant.stock}

@router.post("/stores/{store_id}/whatsapp")
def set_whatsapp(store_id: int, data: WhatsAppConfigIn, session: Session = Depends(get_session)):
    """Connect a store's WhatsApp number. The token is stored but never sent back."""
    store = session.get(Store, store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="Store not found")
    store.whatsapp_phone_number_id = data.phone_number_id
    store.whatsapp_access_token = data.access_token
    store.confirmation_template = data.confirmation_template
    store.template_language = data.template_language
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="This phone number id belongs to another store")
    return {"connected": True, "confirmation_template": store.confirmation_template}


@router.post("/orders/{order_id}/send-confirmation")
def send_confirmation(order_id: int, session: Session = Depends(get_session)):
    """Send (or resend) the confirmation message through the store's real WhatsApp number."""
    order = session.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    store = session.get(Store, order.store_id)
    messenger = wa.messenger_for_store(store)
    if messenger is None:
        raise HTTPException(status_code=409, detail="WhatsApp is not connected for this store")
    try:
        start_confirmation(session, order, messenger)
    except InvalidTransition as e:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(e))
    except MessengerError as e:
        session.rollback()
        raise HTTPException(status_code=502, detail=f"WhatsApp send failed: {e}")
    session.commit()
    return {"status": order.status}


@router.post("/stores/{store_id}/reminders")
def set_reminders(store_id: int, data: ReminderConfigIn, session: Session = Depends(get_session)):
    """Delivery-day reminder settings: template name, local hour, and the store's timezone."""
    store = session.get(Store, store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="Store not found")
    store.reminder_template = data.reminder_template
    store.reminder_hour = data.reminder_hour
    store.timezone_name = data.timezone_name
    session.commit()
    return {"reminder_template": store.reminder_template, "reminder_hour": store.reminder_hour,
            "timezone_name": store.timezone_name}


@router.post("/reminders/run")
def run_reminders_now(session: Session = Depends(get_session)):
    """Run the reminder job right now (the background loop does the same every few minutes)."""
    result = run_reminders(session)
    return {"sent": result.sent, "failed": result.failed}

@router.post("/variants/{variant_id}/price")
def set_price(variant_id: int, data: PriceIn, session: Session = Depends(get_session)):
    """Catalog price in whole currency units. WhatsApp orders are always priced from here."""
    variant = session.get(Variant, variant_id)
    if variant is None:
        raise HTTPException(status_code=404, detail="Variant not found")
    variant.price = data.price
    session.commit()
    return {"variant_id": variant.id, "price": variant.price}


@router.post("/stores/{store_id}/agent-key")
def create_agent_key(store_id: int, session: Session = Depends(get_session)):
    """Make (or replace) the store's WhatsApp-agent key. It is shown ONCE; only its hash is stored."""
    store = session.get(Store, store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="Store not found")
    key = new_agent_key()
    store.agent_key_hash = hash_agent_key(key)
    session.commit()
    return {"agent_key": key, "note": "Save it now. It cannot be shown again, only replaced."}
