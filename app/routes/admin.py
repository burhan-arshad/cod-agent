"""Admin API: store onboarding, catalog, human call queue. Protected by ADMIN_API_KEY.
(Real per-store user logins come later.)"""
import hmac
import os
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.tables import Customer, Order, Product, StatusHistory, Store, Variant
from app.services.orders import call_queue, order_lines, record_call_result
from app.services.status_machine import InvalidTransition
from app.services.templates import TEXTS


def require_admin(x_admin_key: str = Header(default="")):
    expected = os.getenv("ADMIN_API_KEY", "")
    if not expected or not hmac.compare_digest(x_admin_key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Invalid admin key")


router = APIRouter(dependencies=[Depends(require_admin)])


class StoreIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    business_description: str = Field(default="an online store", max_length=200)
    default_country: str = Field(default="PK", pattern=r"^[A-Za-z]{2}$")
    reply_language: str = "english"
    currency: str = Field(default="PKR", min_length=3, max_length=5)
    shopify_domain: str | None = Field(default=None, max_length=100)
    shopify_webhook_secret: str | None = Field(default=None, max_length=100)

    @field_validator("reply_language")
    @classmethod
    def language_must_exist(cls, value: str) -> str:
        if value not in TEXTS:
            raise ValueError(f"Unsupported language. Choose one of: {', '.join(TEXTS)}")
        return value


class VariantIn(BaseModel):
    label: str = Field(min_length=1, max_length=60)
    stock: int = Field(default=0, ge=0)
    shopify_variant_id: int | None = None


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    variants: list[VariantIn] = Field(min_length=1)


class CallResultIn(BaseModel):
    result: Literal["confirmed", "cancelled", "no_answer"]
    actor: str = Field(min_length=1, max_length=40)
    new_address: str | None = Field(default=None, max_length=255)
    note: str | None = Field(default=None, max_length=300)


@router.post("/stores", status_code=201)
def create_store(data: StoreIn, session: Session = Depends(get_session)):
    store = Store(**data.model_dump() | {"default_country": data.default_country.upper()})
    session.add(store)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="This Shopify domain is already registered")
    return {"id": store.id}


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
                "total": sum(l["quantity"] * l["unit_price"] for l in lines),
                "customer_note": order.customer_note,
                "call_attempts": order.call_attempts,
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