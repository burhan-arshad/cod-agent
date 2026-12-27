import hmac
import json
import os

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.db import get_session
from app.services import whatsapp as wa
from app.services.llm import llm_from_env
from app.services.meta_security import verify_meta_signature

router = APIRouter()
llm = llm_from_env()


@router.get("/webhooks/whatsapp")
def verify_webhook(
    mode: str = Query(default="", alias="hub.mode"),
    token: str = Query(default="", alias="hub.verify_token"),
    challenge: str = Query(default="", alias="hub.challenge"),
):
    """Meta calls this once when you save the webhook URL in the App Dashboard."""
    expected = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
    if expected and mode == "subscribe" and hmac.compare_digest(token.encode(), expected.encode()):
        return PlainTextResponse(challenge)
    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/webhooks/whatsapp")
async def receive_webhook(
    request: Request,
    x_hub_signature_256: str = Header(default=""),
    session: Session = Depends(get_session),
):
    body = await request.body()
    if not verify_meta_signature(body, x_hub_signature_256, os.getenv("WHATSAPP_APP_SECRET", "")):
        raise HTTPException(status_code=401, detail="Invalid signature")
    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(status_code=400, detail="Body is not JSON")

    handled = 0
    for message in wa.extract_messages(payload):
        if wa.process_inbound(session, message, llm):
            handled += 1
    return {"handled": handled}  # always 200 after a valid signature, so Meta does not retry