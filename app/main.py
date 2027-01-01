
import asyncio
import os
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models.tables  # noqa: F401  (registers tables)
from app.db import Base, engine
from app.services.scheduler import reminder_loop
from app.routes import admin, agent, dev, shopify, whatsapp, messages, dispatch, insights, payments, accounts
from app.services import secrets_box
from app.services.migrate import add_missing_columns


@asynccontextmanager
async def lifespan(_: FastAPI):
    secrets_box.check_ready()
    if os.getenv("DEV_FAKE_WHATSAPP") == "1" and os.getenv("APP_ENV") != "dev":
        raise RuntimeError("DEV_FAKE_WHATSAPP=1 is only allowed with APP_ENV=dev")
    Base.metadata.create_all(engine)
    add_missing_columns(engine)
    task = None
    minutes = int(os.getenv("REMINDER_INTERVAL_MINUTES", "15"))  # 0 turns the loop off
    if minutes > 0:
        task = asyncio.create_task(reminder_loop(minutes * 60))
    yield
    if task is not None:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="ParcelPilot", lifespan=lifespan)

# Which websites may call this API from a browser (the React app). Comma separated.
origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Authorization", "X-Admin-Key", "X-Agent-Key", "Content-Type",
                   "X-Shopify-Hmac-Sha256", "X-Shopify-Shop-Domain", "X-Hub-Signature-256"],  # Test lab
    expose_headers=["Retry-After"],
)
app.include_router(shopify.router)
app.include_router(admin.router)
app.include_router(whatsapp.router)
app.include_router(agent.router)
app.include_router(messages.router)
app.include_router(dispatch.router)
app.include_router(insights.router)
app.include_router(payments.router)
app.include_router(accounts.router)
if os.getenv("APP_ENV") == "dev":  # never enabled in production
    app.include_router(dev.router)


@app.get("/health")
def health():
    return {"status": "ok"}
