from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.routes.admin import require_admin
from app.services.courier import get_courier
from app.services.dispatch import dispatch_confirmed
from app.models.tables import Store
from app.services.tracking import poll_store 
from app.services.whatsapp import messenger_for_store
from pydantic import BaseModel, Field
from app.services.orders import order_lines, order_total
from app.models.tables import Customer, Order, Shipment
from fastapi import Response
from app.services.followup import failed_deliveries

router = APIRouter(dependencies=[Depends(require_admin)])


@router.post("/stores/{store_id}/dispatch")
def dispatch_all(store_id: int, session: Session = Depends(get_session)):
    courier = get_courier(session.get(Store, store_id))
    if courier is None:
        raise HTTPException(status_code=503, detail="PostEx is not connected yet (mock works with APP_ENV=dev)")
    return dispatch_confirmed(session, store_id, courier, _messenger(session, store_id))


def _messenger(session: Session, store_id: int):
    store = session.get(Store, store_id)
    return messenger_for_store(store) if store else None


@router.post("/stores/{store_id}/poll")
def poll(store_id: int, session: Session = Depends(get_session)):
    courier = get_courier(session.get(Store, store_id))
    if courier is None:
        raise HTTPException(status_code=503, detail="Save a PostEx token in Settings first")
    return {"changed": poll_store(session, store_id, courier, _messenger(session, store_id))}


@router.get("/stores/{store_id}/shipments/problems")
def problems(store_id: int, session: Session = Depends(get_session)):
    rows = session.scalars(
        select(Shipment).where(Shipment.store_id == store_id, Shipment.state != "booked").order_by(Shipment.id)
    ).all()
    return [{"order_id": s.order_id, "state": s.state, "error": s.error} for s in rows]

class PostExIn(BaseModel):
    token: str = Field(min_length=5, max_length=300)
    pickup_code: str | None = Field(default=None, max_length=50)


@router.post("/stores/{store_id}/postex")
def save_postex(store_id: int, data: PostExIn, session: Session = Depends(get_session)):
    store = session.get(Store, store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="Store not found")
    store.postex_token, store.postex_pickup_code = data.token.strip(), data.pickup_code
    session.commit()
    return {"id": store.id}


@router.post("/orders/{order_id}/booking-not-found")
def booking_not_found(order_id: int, session: Session = Depends(get_session)):
    """The seller checked the courier portal: no parcel there, so a retry is safe."""
    shipment = session.scalar(select(Shipment).where(Shipment.order_id == order_id, Shipment.state == "unknown"))
    if shipment is None:
        raise HTTPException(status_code=404, detail="No unclear booking for this order")
    shipment.state = "failed"
    session.commit()
    return {"order_id": order_id}


def _to_ship(session: Session, store_id: int) -> list[Order]:
    return list(session.scalars(
        select(Order).where(Order.store_id == store_id, Order.status == "Dispatched").order_by(Order.id)))


@router.get("/stores/{store_id}/loadsheet")
def loadsheet(store_id: int, session: Session = Depends(get_session)):
    rows = []
    for order in _to_ship(session, store_id):
        customer = session.get(Customer, order.customer_id)
        rows.append({"order_id": order.id, "tracking": order.tracking_number, "name": customer.name,
                     "phone": customer.phone, "address": order.shipping_address, "city": order.city,
                     "cod": order_total(session, order), "items": order_lines(session, order)})
    return rows


@router.get("/stores/{store_id}/airway-bills")
def airway_bills(store_id: int, session: Session = Depends(get_session)):
    courier = get_courier(session.get(Store, store_id))
    if not hasattr(courier, "airway_bill"):
        raise HTTPException(status_code=503, detail="Airway bills need a PostEx token (the mock has none)")
    trackings = [o.tracking_number for o in _to_ship(session, store_id)
                 if o.tracking_number and not o.tracking_number.startswith("MOCK-")]
    pdf = courier.airway_bill(trackings) if trackings else None
    if pdf is None:
        raise HTTPException(status_code=502, detail="No airway bill PDF. Print it from the PostEx portal.")
    return Response(pdf, media_type="application/pdf")

@router.get("/stores/{store_id}/failed-deliveries")
def failed(store_id: int, session: Session = Depends(get_session)):
    return failed_deliveries(session, store_id)