from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.tables import Order
from app.routes.admin import require_admin
from app.services.insights import bulk_alerts, city_report, return_risk

router = APIRouter(dependencies=[Depends(require_admin)])


@router.get("/stores/{store_id}/insights")
def insights(store_id: int, session: Session = Depends(get_session)):
    return {"cities": city_report(session, store_id), "alerts": bulk_alerts(session, store_id)}


@router.get("/orders/{order_id}/risk")
def risk(order_id: int, session: Session = Depends(get_session)):
    order = session.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return return_risk(session, order)