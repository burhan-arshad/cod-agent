import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models.tables  # noqa: F401  (registers tables)
from app.db import Base, engine
from app.routes import admin, dev, shopify, whatsapp


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="COD Order Verification Agent", lifespan=lifespan)

# Which websites may call this API from a browser (the React app). Comma separated.
origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST"],
    allow_headers=["X-Admin-Key", "Content-Type"],
)
app.include_router(shopify.router)
app.include_router(admin.router)
app.include_router(whatsapp.router)
if os.getenv("APP_ENV") == "dev":  # never enabled in production
    app.include_router(dev.router)


@app.get("/health")
def health():
    return {"status": "ok"}