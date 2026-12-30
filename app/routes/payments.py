from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_session
from app.routes.admin import require_admin
from app.services.payments import reconciliation, record_payments

router = APIRouter(dependencies=[Depends(require_admin)])


class PaymentsIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


@router.get("/stores/{store_id}/reconciliation")
def get_reconciliation(store_id: int, session: Session = Depends(get_session)):
    return reconciliation(session, store_id)


@router.post("/stores/{store_id}/payments")
def add_payments(store_id: int, data: PaymentsIn, session: Session = Depends(get_session)):
    return record_payments(session, store_id, data.text)