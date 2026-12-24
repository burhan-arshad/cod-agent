from contextlib import asynccontextmanager

from fastapi import FastAPI

import app.models.tables  # noqa: F401  (registers tables)
from app.db import Base, engine
from app.routes import shopify


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="COD Order Verification Agent", lifespan=lifespan)
app.include_router(shopify.router)


@app.get("/health")
def health():
    return {"status": "ok"}