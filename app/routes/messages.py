from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.tables import Message
from app.routes.admin import require_admin
from app.services import outbox
from app.models.tables import ChatDraft

router = APIRouter(dependencies=[Depends(require_admin)])


@router.get("/stores/{store_id}/messages/manual")
def manual_list(store_id: int, session: Session = Depends(get_session)):
    rows = session.scalars(
        select(Message).where(Message.store_id == store_id, Message.status == "manual").order_by(Message.id)
    ).all()
    count = outbox.service_count_this_month(session, store_id)
    chats = session.scalars(
        select(ChatDraft).where(ChatDraft.store_id == store_id, ChatDraft.needs_human.is_(True))
    ).all()
    return {
        "service_this_month": count, "limit": outbox.FREE_LIMIT, "warning": count >= outbox.WARN_AT,
        "items": [{"id": m.id, "order_id": m.order_id, "phone": m.phone, "body": m.body,
                   "link": f"https://wa.me/{m.phone.lstrip('+')}?text={quote(m.body)}"} for m in rows],
        "chats": [{"id": c.id, "phone": c.phone, "details": c.data} for c in chats],
    }


@router.post("/messages/{message_id}/sent")
def mark_sent(message_id: int, session: Session = Depends(get_session)):
    message = session.get(Message, message_id)
    if message is None or message.status != "manual":
        raise HTTPException(status_code=404, detail="No waiting message with this id")
    message.status = "manual_sent"
    session.commit()
    return {"id": message.id}

@router.post("/chats/{draft_id}/done")
def close_chat(draft_id: int, session: Session = Depends(get_session)):
    draft = session.get(ChatDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Chat not found")
    session.delete(draft)
    session.commit()
    return {"id": draft_id}