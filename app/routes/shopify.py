import json
import os

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import get_session
from app.services.intake import intake_shopify_order
from app.services.shopify_security import verify_hmac

router = APIRouter()


@router.post("/webhooks/shopify/orders")
async def shopify_orders(
    request: Request,
    x_shopify_hmac_sha256: str = Header(default=""),
    session: Session = Depends(get_session),
):
    body = await request.body()
    secret = os.getenv("SHOPIFY_WEBHOOK_SECRET", "")
    if not secret or not verify_hmac(body, x_shopify_hmac_sha256, secret):
        raise HTTPException(status_code=401, detail="Invalid signature")

    payload = json.loads(body)
    try:
        order, created = intake_shopify_order(session, payload)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    session.commit()
    return {"order_id": order.id, "created": created}