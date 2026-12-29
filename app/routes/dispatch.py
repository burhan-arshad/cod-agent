from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.tables import Shipment
from app.routes.admin import require_admin
from app.services.courier import get_courier
from app.services.dispatch import dispatch_confirmed
from app.models.tables import Store
from app.services.tracking import poll_store 
from app.services.whatsapp import messenger_for_store

router = APIRouter(dependencies=[Depends(require_admin)])


@router.post("/stores/{store_id}/dispatch")
def dispatch_all(store_id: int, session: Session = Depends(get_session)):
    courier = get_courier()
    if courier is None:
        raise HTTPException(status_code=503, detail="PostEx is not connected yet (mock works with APP_ENV=dev)")
    return dispatch_confirmed(session, store_id, courier, _messenger(session, store_id))


def _messenger(session: Session, store_id: int):
    store = session.get(Store, store_id)
    return messenger_for_store(store) if store else None


@router.post("/stores/{store_id}/poll")
def poll(store_id: int, session: Session = Depends(get_session)):
    courier = get_courier()
    if courier is None:
        raise HTTPException(status_code=503, detail="PostEx is not connected yet")
    return {"changed": poll_store(session, store_id, courier, _messenger(session, store_id))}


@router.get("/stores/{store_id}/shipments/problems")
def problems(store_id: int, session: Session = Depends(get_session)):
    rows = session.scalars(
        select(Shipment).where(Shipment.store_id == store_id, Shipment.state != "booked").order_by(Shipment.id)
    ).all()
    return [{"order_id": s.order_id, "state": s.state, "error": s.error} for s in rows]