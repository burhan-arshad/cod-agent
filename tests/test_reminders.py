import asyncio
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.db import get_session
from app.main import app
from app.services import whatsapp as wa
from app.services.messaging import FakeMessenger, MessengerError
from app.services.orders import transition
from app.services.reminders import run_reminders, validate_timezone
from app.services.scheduler import reminder_loop

UTC = timezone.utc
DAY = date(2026, 12, 28)
TEN_AM_PKT = datetime(2026, 12, 28, 5, 0, tzinfo=UTC)  # 10:00 in Karachi (UTC+5)
H = {"X-Admin-Key": "adminkey"}


class FlakyMessenger(FakeMessenger):
    def __init__(self, failures):
        super().__init__()
        self.failures = failures

    def send_template(self, phone, name, language, params):
        if self.failures > 0:
            self.failures -= 1
            raise MessengerError("131000: temporary problem")
        super().send_template(phone, name, language, params)


@pytest.fixture
def ready(session, store):
    store.whatsapp_phone_number_id, store.whatsapp_access_token = "PN1", "token-123456"
    store.reminder_template, store.reminder_hour, store.timezone_name = "delivery_reminder", 9, "Asia/Karachi"
    session.commit()
    return store


@pytest.fixture
def fake(monkeypatch):
    messenger = FakeMessenger()
    monkeypatch.setattr(wa, "messenger_for_store", lambda store: messenger)
    return messenger


def dispatch(session, order, expected=DAY):
    for step in ("Confirming", "Confirmed", "Packed", "Dispatched"):
        transition(session, order, step, "human:Ali")
    order.expected_delivery_date = expected
    session.commit()
    return order


def test_reminder_goes_out_on_the_delivery_day(session, ready, fake, order):
    dispatch(session, order)
    result = run_reminders(session, now=TEN_AM_PKT)
    assert (result.sent, result.failed) == (1, 0)
    assert fake.templates == [{"phone": "+923001234567", "name": "delivery_reminder", "language": "en",
                               "params": ["Ali", str(order.id), "PKR 5000"]}]
    assert order.reminder_sent_at is not None


def test_each_order_gets_only_one_reminder(session, ready, fake, order):
    dispatch(session, order)
    run_reminders(session, now=TEN_AM_PKT)
    again = run_reminders(session, now=TEN_AM_PKT + timedelta(hours=1))
    assert again.sent == 0 and len(fake.templates) == 1


@pytest.mark.parametrize("now", [
    datetime(2026, 12, 28, 3, 30, tzinfo=UTC),   # 08:30 in Karachi: before the reminder hour
    datetime(2026, 12, 27, 5, 0, tzinfo=UTC),    # the day before
    datetime(2026, 12, 29, 5, 0, tzinfo=UTC),    # the day after: a late "arrives today" would be wrong
])
def test_no_reminder_at_the_wrong_time(session, ready, fake, order, now):
    dispatch(session, order)
    assert run_reminders(session, now=now).sent == 0 and fake.templates == []


def test_the_stores_timezone_decides_which_day_it_is(session, ready, fake, order):
    ready.reminder_hour = 0
    dispatch(session, order)
    late_evening_utc = datetime(2026, 12, 27, 22, 0, tzinfo=UTC)  # already 03:00 on the 28th in Karachi
    assert run_reminders(session, now=late_evening_utc).sent == 1

    ready.timezone_name = "UTC"
    order.reminder_sent_at = None
    session.commit()
    fake.templates.clear()
    assert run_reminders(session, now=late_evening_utc).sent == 0  # in UTC it is still the 27th


def test_failed_send_is_retried_on_the_next_run(session, ready, monkeypatch, order):
    flaky = FlakyMessenger(failures=1)
    monkeypatch.setattr(wa, "messenger_for_store", lambda store: flaky)
    dispatch(session, order)
    first = run_reminders(session, now=TEN_AM_PKT)
    assert (first.sent, first.failed) == (0, 1) and order.reminder_sent_at is None
    second = run_reminders(session, now=TEN_AM_PKT + timedelta(minutes=15))
    assert (second.sent, second.failed) == (1, 0) and order.reminder_sent_at is not None


def test_only_dispatched_orders_with_a_date_get_a_reminder(session, ready, fake, order):
    dispatch(session, order)
    transition(session, order, "Delivered", "human:Ali")
    session.commit()
    assert run_reminders(session, now=TEN_AM_PKT).sent == 0   # already delivered

    order.status, order.reminder_sent_at, order.expected_delivery_date = "Dispatched", None, None
    session.commit()
    assert run_reminders(session, now=TEN_AM_PKT).sent == 0   # no date given


def test_stores_without_a_template_or_whatsapp_send_nothing(session, ready, fake, monkeypatch, order):
    dispatch(session, order)
    ready.reminder_template = None
    session.commit()
    assert run_reminders(session, now=TEN_AM_PKT).sent == 0

    ready.reminder_template = "delivery_reminder"
    session.commit()
    monkeypatch.setattr(wa, "messenger_for_store", lambda store: None)
    assert run_reminders(session, now=TEN_AM_PKT).sent == 0


def test_validate_timezone():
    assert validate_timezone("Asia/Karachi") == "Asia/Karachi"
    for bad in ("Mars/Base", "", "../etc/passwd"):
        with pytest.raises(ValueError):
            validate_timezone(bad)


def test_loop_runs_the_job_again_and_again_and_survives_errors():
    calls = []

    def job():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("first run explodes")

    async def main():
        task = asyncio.create_task(reminder_loop(0.01, job))
        await asyncio.sleep(0.2)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(main())
    assert len(calls) >= 3


# ---------- API
@pytest.fixture
def client(session, monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", "adminkey")
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


def store_today(store):
    return datetime.now(UTC).astimezone(ZoneInfo(store.timezone_name)).date()


def packed(session, order):
    for step in ("Confirming", "Confirmed", "Packed"):
        transition(session, order, step, "human:Ali")
    session.commit()


def test_dispatch_saves_the_expected_delivery_date(client, session, store, order):
    packed(session, order)
    day = (store_today(store) + timedelta(days=2)).isoformat()
    r = client.post(f"/orders/{order.id}/status",
                    json={"status": "Dispatched", "actor": "Ali", "expected_delivery_date": day}, headers=H)
    assert r.status_code == 200
    listed = client.get(f"/stores/{store.id}/orders", headers=H).json()[0]
    assert listed["expected_delivery_date"] == day and listed["reminder_sent"] is False


def test_expected_date_rules(client, session, store, order):
    packed(session, order)
    url = f"/orders/{order.id}/status"
    tomorrow = (store_today(store) + timedelta(days=1)).isoformat()
    yesterday = (store_today(store) - timedelta(days=1)).isoformat()
    assert client.post(url, json={"status": "Cancelled", "actor": "Ali", "expected_delivery_date": tomorrow}, headers=H).status_code == 422
    assert client.post(url, json={"status": "Dispatched", "actor": "Ali", "expected_delivery_date": yesterday}, headers=H).status_code == 422
    assert client.post(url, json={"status": "Dispatched", "actor": "Ali", "expected_delivery_date": "not-a-date"}, headers=H).status_code == 422
    session.refresh(order)
    assert order.status == "Packed"


def test_reminder_settings_endpoint(client, session, store):
    body = {"reminder_template": "delivery_reminder", "reminder_hour": 10, "timezone_name": "Asia/Karachi"}
    r = client.post(f"/stores/{store.id}/reminders", json=body, headers=H)
    assert r.status_code == 200 and r.json() == body
    assert client.post(f"/stores/{store.id}/reminders", json={**body, "timezone_name": "Mars/Base"}, headers=H).status_code == 422
    assert client.post(f"/stores/{store.id}/reminders", json={**body, "reminder_hour": 24}, headers=H).status_code == 422
    assert client.post(f"/stores/{store.id}/reminders", json={**body, "reminder_template": "Bad Name"}, headers=H).status_code == 422
    assert client.post("/stores/999/reminders", json=body, headers=H).status_code == 404


def test_store_can_be_created_with_a_timezone(client):
    ok = client.post("/stores", json={"name": "Shop", "timezone_name": "Asia/Karachi"}, headers=H)
    assert ok.status_code == 201
    assert client.post("/stores", json={"name": "Shop2", "timezone_name": "Nowhere/Land"}, headers=H).status_code == 422


def test_run_endpoint_sends_due_reminders(client, session, ready, fake, order, monkeypatch):
    dispatch(session, order, expected=store_today(ready))
    ready.reminder_hour = 0  # so the test passes at any time of day
    session.commit()
    r = client.post("/reminders/run", headers=H)
    assert r.status_code == 200 and r.json() == {"sent": 1, "failed": 0}
    assert client.post("/reminders/run").status_code == 401
    assert client.get(f"/stores/{ready.id}/orders", headers=H).json()[0]["reminder_sent"] is True