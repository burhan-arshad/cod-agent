from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.tables import Account, Order, Store
from app.routes.admin import require_admin
from app.services.accounts import check_password, hash_password, start_session
from app.services.rate_limit import admin_limiter, client_ip

router = APIRouter()


class Credentials(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=120)
    password: str = Field(min_length=8, max_length=100)


def _limit(request: Request) -> str:
    ip = client_ip(request)
    if admin_limiter.blocked_for(ip):
        raise HTTPException(429, "Too many attempts. Try again later.",
                            headers={"Retry-After": str(admin_limiter.blocked_for(ip))})
    return ip


@router.post("/auth/signup", status_code=201)
def signup(data: Credentials, request: Request, session: Session = Depends(get_session)):
    _limit(request)
    account = Account(email=data.email.lower(), password_hash=hash_password(data.password))
    session.add(account)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "This email is already registered")
    return {"token": start_session(session, account)}


@router.post("/auth/login")
def login(data: Credentials, request: Request, session: Session = Depends(get_session)):
    ip = _limit(request)
    account = session.scalar(select(Account).where(Account.email == data.email.lower()))
    if account is None or not check_password(data.password, account.password_hash):
        admin_limiter.record_failure(ip)
        raise HTTPException(401, "Wrong email or password")
    if account.suspended:
        raise HTTPException(403, "This account is suspended")
    admin_limiter.reset(ip)
    return {"token": start_session(session, account)}


def platform_only(request: Request, _=Depends(require_admin)):
    if request.state.account is not None:
        raise HTTPException(403, "Admin only")


@router.get("/admin/accounts", dependencies=[Depends(platform_only)])
def accounts(session: Session = Depends(get_session)):
    rows = []
    for a in session.scalars(select(Account).order_by(Account.id)):
        stores = session.scalars(select(Store).where(Store.owner_id == a.id)).all()
        orders = session.scalar(select(func.count(Order.id)).where(Order.store_id.in_([s.id for s in stores])))
        rows.append({"id": a.id, "email": a.email, "suspended": a.suspended,
                     "stores": [s.name for s in stores], "orders": orders})
    free = session.scalars(select(Store).where(Store.owner_id.is_(None))).all()
    return {"accounts": rows, "unassigned": [{"id": s.id, "name": s.name} for s in free]}


class Suspend(BaseModel):
    suspended: bool


@router.post("/admin/accounts/{account_id}/suspend", dependencies=[Depends(platform_only)])
def suspend(account_id: int, data: Suspend, session: Session = Depends(get_session)):
    account = session.get(Account, account_id)
    if account is None:
        raise HTTPException(404, "Account not found")
    account.suspended = data.suspended
    if data.suspended:
        account.session_hash = None
    session.commit()
    return {"id": account.id}


@router.post("/admin/accounts/{account_id}/stores/{store_id}", dependencies=[Depends(platform_only)])
def assign(account_id: int, store_id: int, session: Session = Depends(get_session)):
    store = session.get(Store, store_id)
    if store is None or session.get(Account, account_id) is None:
        raise HTTPException(404, "Not found")
    store.owner_id = account_id
    session.commit()
    return {"id": store.id}
