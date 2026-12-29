"""A tiny background loop that runs the reminder job every few minutes."""
import asyncio
import logging

from starlette.concurrency import run_in_threadpool

from app.db import SessionLocal
from app.services.reminders import run_reminders
from app.services.courier import get_courier
from app.models.tables import Store
from app.services.tracking import poll_store 
from app.services.whatsapp import messenger_for_store
from sqlalchemy import select


logger = logging.getLogger(__name__)


def run_reminder_job() -> None:
    with SessionLocal() as session:
        result = run_reminders(session)
        courier = get_courier()
        for store in session.scalars(select(Store)).all():
            if courier := get_courier(store):
                poll_store(session, store.id, courier, messenger_for_store(store))
    if result.sent or result.failed:
        logger.info("Reminders: %s sent, %s failed", result.sent, result.failed)


async def reminder_loop(interval_seconds: float, job=run_reminder_job) -> None:
    while True:
        try:
            await run_in_threadpool(job)  # the job is normal blocking code, keep it off the event loop
        except Exception:  # one bad run must never stop the loop
            logger.exception("Reminder job failed")
        await asyncio.sleep(interval_seconds)