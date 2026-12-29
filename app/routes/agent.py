"""Routes for the WhatsApp order agent. The agent key can only do these two things, for its own store."""
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from app.services.rate_limit import agent_limiter, client_ip
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.tables import Product, Store, Variant
from app.services import whatsapp as wa
from app.services.agent_keys import hash_agent_key
from app.services.intake import import_agent_order

router = APIRouter(prefix="/agent")


def store_from_agent_key(request: Request, x_agent_key: str = Header(default=""),
                         session: Session = Depends(get_session)) -> Store:
    ip = client_ip(request)
    wait = agent_limiter.blocked_for(ip)
    if wait:
        raise HTTPException(status_code=429, detail="Too many wrong keys. Try again later.",
                            headers={"Retry-After": str(wait)})
    store = None
    if x_agent_key:
        store = session.scalar(select(Store).where(Store.agent_key_hash == hash_agent_key(x_agent_key)))
    if store is None:
        agent_limiter.record_failure(ip)
        raise HTTPException(status_code=401, detail="Invalid agent key")
    agent_limiter.reset(ip)
    return store


class ImportItem(BaseModel):
    variant_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=100)


class ImportOrderIn(BaseModel):
    external_id: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9._:-]+$")
    customer_name: str = Field(min_length=1, max_length=100)
    phone: str = Field(min_length=3, max_length=30)
    address: str = Field(min_length=5, max_length=255)
    items: list[ImportItem] = Field(min_length=1, max_length=30)
    city: str | None = Field(default=None, max_length=60)


@router.get("/catalog")
def catalog(store: Store = Depends(store_from_agent_key), session: Session = Depends(get_session)):
    """What the agent may sell: variant ids, names, prices and stock of THIS store only."""
    rows = session.execute(
        select(Variant, Product.name)
        .join(Product, Variant.product_id == Product.id)
        .where(Product.store_id == store.id)
        .order_by(Variant.id)
    ).all()
    return [
        {"variant_id": v.id, "product": name, "label": v.label, "price": v.price, "stock": v.stock}
        for v, name in rows
    ]


@router.post("/orders/import")
def import_order(data: ImportOrderIn, store: Store = Depends(store_from_agent_key),
                 session: Session = Depends(get_session)):
    try:
        order, created = import_agent_order(
            session, store, external_id=data.external_id, customer_name=data.customer_name.strip(),
            phone=data.phone, address=data.address.strip(), city=data.city,
            items=[(item.variant_id, item.quantity) for item in data.items],
        )
    except ValueError as e:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(e))
    session.commit()
    confirmation_sent = wa.auto_confirm(session, store, order, created)
    return {"order_id": order.id, "created": created, "status": order.status,
            "confirmation_sent": confirmation_sent}