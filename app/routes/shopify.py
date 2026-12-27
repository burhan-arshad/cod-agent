import json

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.tables import Store
from app.services.intake import intake_shopify_order
from app.services.shopify_security import verify_hmac
from app.services import whatsapp as wa

router = APIRouter()


@router.post("/webhooks/shopify/orders")
async def shopify_orders(
    request: Request,
    x_shopify_hmac_sha256: str = Header(default=""),
    x_shopify_shop_domain: str = Header(default=""),
    session: Session = Depends(get_session),
):
    body = await request.body()
    store = session.scalar(select(Store).where(Store.shopify_domain == x_shopify_shop_domain))
    secret = store.shopify_webhook_secret if store else None
    # Same answer for "unknown shop" and "bad signature": do not reveal which shops exist.
    if not store or not secret or not verify_hmac(body, x_shopify_hmac_sha256, secret):
        raise HTTPException(status_code=401, detail="Invalid signature")

    payload = json.loads(body)
    try:
        order, created = intake_shopify_order(session, store, payload)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    session.commit()

    # New clean order + store has WhatsApp connected: ask the customer to confirm right away.
    confirmation_sent = False
    if created and order.status == "New":
        messenger = wa.messenger_for_store(store)
        if messenger is not None:
            confirmation_sent = wa.try_start_confirmation(session, order, messenger)
    return {"order_id": order.id, "created": created, "confirmation_sent": confirmation_sent}