"""Development-only routes to test the confirmation flow with a fake sender."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.tables import Order, Store
from app.services.confirmation import start_confirmation
from app.services.llm import llm_from_env
from app.services.messaging import FakeMessenger
from app.services.status_machine import InvalidTransition
from app.services.messaging import dev_messenger as messenger
from app.services.chat_order import handle_incoming
from app.services.outbox import record 
from app.services.phone import normalize_phone
from app.services.courier import mock_courier

router = APIRouter(prefix="/dev")
llm = llm_from_env()


class Incoming(BaseModel):
    store_id: int
    phone: str
    text: str


@router.post("/orders/{order_id}/start")
def start(order_id: int, session: Session = Depends(get_session)):
    order = session.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    try:
        start_confirmation(session, order, messenger)
    except InvalidTransition as e:
        raise HTTPException(status_code=409, detail=str(e))
    session.commit()
    return {"status": order.status}


@router.post("/incoming")
def incoming(msg: Incoming, session: Session = Depends(get_session)):
    store = session.get(Store, msg.store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="Store not found")
    try:  # like a real message, it opens the 24h window
        record(session, store.id, normalize_phone(msg.phone, store.default_country), "in", "")
        session.flush()
    except ValueError:
        pass
    order = handle_incoming(session, store, msg.phone, msg.text, messenger, llm)
    session.commit()
    return {"order_status": order.status if order else None}


@router.get("/outbox")
def outbox():
    return messenger.sent

@router.post("/courier-status")
def courier_status(tracking: str, status: str):
    """Pretend the courier moved a parcel: out_for_delivery, delivered or returned."""
    mock_courier.statuses[tracking] = status
    return {"tracking": tracking, "status": status}