import base64
import hashlib
import hmac
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import get_session
from app.main import app
from app.models.tables import Order, ProcessedMessage
from app.services import whatsapp as wa
from app.services.confirmation import build_template_params, start_confirmation
from app.services.intake import intake_shopify_order
from app.services.messaging import FakeMessenger, MessengerError
from app.services.meta_security import verify_meta_signature
from app.services.whatsapp import WhatsAppMessenger, extract_messages
from tests.conftest import shopify_payload

SECRET = "metasecret"
H = {"X-Admin-Key": "adminkey"}


def meta_sig(body: bytes) -> dict:
    return {"X-Hub-Signature-256": "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()}


def meta_payload(text="1", message_id="wamid.1", phone_number_id="PN1", sender="923001234567", kind="text"):
    message = {"from": sender, "id": message_id, "timestamp": "1", "type": kind}
    if kind == "text":
        message["text"] = {"body": text}
    return {"object": "whatsapp_business_account", "entry": [{"id": "WABA", "changes": [{
        "field": "messages",
        "value": {"messaging_product": "whatsapp", "metadata": {"phone_number_id": phone_number_id},
                  "messages": [message]}}]}]}


class FailingMessenger(FakeMessenger):
    def send_text(self, phone, text):
        raise MessengerError("131047: outside the 24 hour window")

    def send_template(self, phone, name, language, params):
        raise MessengerError("132001: template does not exist")


@pytest.fixture
def connected(session, store):
    store.whatsapp_phone_number_id = "PN1"
    store.whatsapp_access_token = "token-123456"
    store.confirmation_template = "order_confirmation"
    session.commit()
    return store


@pytest.fixture
def fake(monkeypatch):
    messenger = FakeMessenger()
    monkeypatch.setattr(wa, "messenger_for_store", lambda store: messenger)
    return messenger


@pytest.fixture
def client(session, monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", "adminkey")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", SECRET)
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "verifyme")
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


def post_meta(client, payload):
    body = json.dumps(payload).encode()
    return client.post("/webhooks/whatsapp", content=body, headers=meta_sig(body))


# ---------- signature and handshake
def test_meta_signature():
    body = b'{"a": 1}'
    good = meta_sig(body)["X-Hub-Signature-256"]
    assert verify_meta_signature(body, good, SECRET)
    assert not verify_meta_signature(body, good, "other")
    assert not verify_meta_signature(b'{"a": 2}', good, SECRET)
    assert not verify_meta_signature(body, good.replace("sha256=", ""), SECRET)
    assert not verify_meta_signature(body, good, "")


def test_webhook_handshake(client):
    ok = client.get("/webhooks/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": "verifyme", "hub.challenge": "1158201444"})
    assert ok.status_code == 200 and ok.text == "1158201444"
    bad = client.get("/webhooks/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "1"})
    assert bad.status_code == 403
    assert client.get("/webhooks/whatsapp").status_code == 403


def test_handshake_is_closed_when_no_verify_token_is_configured(client, monkeypatch):
    monkeypatch.delenv("WHATSAPP_VERIFY_TOKEN")
    r = client.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "", "hub.challenge": "1"})
    assert r.status_code == 403


def test_post_needs_a_valid_signature(client):
    body = json.dumps(meta_payload()).encode()
    assert client.post("/webhooks/whatsapp", content=body).status_code == 401
    assert client.post("/webhooks/whatsapp", content=body, headers={"X-Hub-Signature-256": "sha256=00"}).status_code == 401


# ---------- parsing
def test_extract_text_button_and_interactive_messages():
    assert extract_messages(meta_payload(text="haan"))[0].text == "haan"

    button = meta_payload(kind="button")
    button["entry"][0]["changes"][0]["value"]["messages"][0]["button"] = {"text": "Confirm", "payload": "p"}
    assert extract_messages(button)[0].text == "Confirm"

    interactive = meta_payload(kind="interactive")
    interactive["entry"][0]["changes"][0]["value"]["messages"][0]["interactive"] = {
        "button_reply": {"id": "1", "title": "Cancel"}}
    assert extract_messages(interactive)[0].text == "Cancel"


def test_extract_ignores_statuses_and_unsupported_types_become_blank():
    statuses = {"entry": [{"changes": [{"field": "messages", "value": {
        "metadata": {"phone_number_id": "PN1"}, "statuses": [{"id": "x", "status": "delivered"}]}}]}]}
    assert extract_messages(statuses) == []
    assert extract_messages({}) == [] and extract_messages({"entry": "junk"}) == []
    audio = extract_messages(meta_payload(kind="audio"))
    assert audio[0].text == "" and audio[0].message_id == "wamid.1" and audio[0].phone_number_id == "PN1"


# ---------- receiving a customer reply
@pytest.fixture
def waiting_order(session, connected, order):
    start_confirmation(session, order, FakeMessenger())
    session.commit()
    return order


def test_customer_reply_confirms_the_order_and_gets_an_answer(client, session, connected, fake, waiting_order):
    r = post_meta(client, meta_payload(text="1"))
    assert r.status_code == 200 and r.json() == {"handled": 1}
    session.refresh(waiting_order)
    assert waiting_order.status == "Confirmed"
    assert "confirm ho gaya" in fake.sent[-1][1]


def test_same_message_id_is_handled_only_once(client, session, connected, fake, waiting_order):
    post_meta(client, meta_payload(text="help me", message_id="wamid.A"))
    sent_after_first = len(fake.sent)
    again = post_meta(client, meta_payload(text="help me", message_id="wamid.A"))
    assert again.json() == {"handled": 0} and len(fake.sent) == sent_after_first
    assert session.scalar(select(func.count(ProcessedMessage.id))) == 1


def test_unknown_number_or_unconnected_store_is_ignored(client, session, store, order):
    session.commit()
    assert post_meta(client, meta_payload(phone_number_id="NOPE")).json() == {"handled": 0}
    store.whatsapp_phone_number_id = "PN1"  # number known, but no access token yet
    session.commit()
    assert post_meta(client, meta_payload(message_id="wamid.2")).json() == {"handled": 0}


def test_failed_reply_does_not_break_the_webhook_and_keeps_the_state(client, session, connected, monkeypatch, waiting_order):
    monkeypatch.setattr(wa, "messenger_for_store", lambda store: FailingMessenger())
    r = post_meta(client, meta_payload(text="1"))
    assert r.status_code == 200  # Meta must not retry
    session.refresh(waiting_order)
    assert waiting_order.status == "Confirmed"


def test_voice_note_gets_the_help_text(client, session, connected, fake, waiting_order):
    post_meta(client, meta_payload(kind="audio"))
    session.refresh(waiting_order)
    assert waiting_order.status == "Confirming" and "samajh nahi aaya" in fake.sent[-1][1]


# ---------- sending
def make_messenger(handler):
    return WhatsAppMessenger("PN1", "token-123456", "v27.0", client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_messenger_sends_text_in_metas_format():
    seen = {}

    def handler(request):
        seen.update(url=str(request.url), auth=request.headers["authorization"], body=json.loads(request.content))
        return httpx.Response(200, json={"messages": [{"id": "wamid.x"}]})

    make_messenger(handler).send_text("+923001234567", "Hello")
    assert seen["url"] == "https://graph.facebook.com/v27.0/PN1/messages"
    assert seen["auth"] == "Bearer token-123456"
    assert seen["body"] == {"messaging_product": "whatsapp", "recipient_type": "individual", "to": "923001234567",
                            "type": "text", "text": {"preview_url": False, "body": "Hello"}}


def test_messenger_sends_template_with_body_parameters():
    seen = {}

    def handler(request):
        seen.update(body=json.loads(request.content))
        return httpx.Response(200, json={})

    make_messenger(handler).send_template("+923001234567", "order_confirmation", "en", ["Ali", "5"])
    template = seen["body"]["template"]
    assert seen["body"]["type"] == "template" and template["name"] == "order_confirmation"
    assert template["language"] == {"code": "en"}
    assert template["components"] == [{"type": "body", "parameters": [
        {"type": "text", "text": "Ali"}, {"type": "text", "text": "5"}]}]


def test_messenger_turns_meta_errors_and_network_errors_into_messenger_error():
    rejected = make_messenger(lambda r: httpx.Response(400, json={"error": {"code": 131047, "message": "Re-engagement"}}))
    with pytest.raises(MessengerError, match="131047: Re-engagement"):
        rejected.send_text("+923001234567", "x")

    def boom(request):
        raise httpx.ConnectError("no network")

    with pytest.raises(MessengerError):
        make_messenger(boom).send_text("+923001234567", "x")
    with pytest.raises(MessengerError, match="HTTP 500"):
        make_messenger(lambda r: httpx.Response(500, text="oops")).send_text("+923001234567", "x")


def test_messenger_for_store_needs_both_number_and_token(store):
    assert wa.messenger_for_store(store) is None
    store.whatsapp_phone_number_id = "PN1"
    assert wa.messenger_for_store(store) is None
    store.whatsapp_access_token = "token-123456"
    assert isinstance(wa.messenger_for_store(store), WhatsAppMessenger)


# ---------- the first message must be a template
def test_confirmation_uses_the_template_when_the_store_has_one(session, connected, order):
    m = FakeMessenger()
    start_confirmation(session, order, m)
    assert m.templates == [{
        "phone": "+923001234567", "name": "order_confirmation", "language": "en",
        "params": ["Ali", str(order.id), "Product A (Size 38) x 2", "PKR 5000", "House 5, Lahore"]}]


def test_confirmation_stays_plain_text_without_a_template(session, store, order):
    m = FakeMessenger()
    start_confirmation(session, order, m)
    assert m.templates == [] and "Total: PKR 5000" in m.sent[0][1]


def test_template_values_never_contain_newlines_or_empty_text(session, connected, order):
    order.shipping_address = "House 5\n\tGali 3     Lahore"
    customer_name = "Ali\nKhan"
    from app.models.tables import Customer
    session.get(Customer, order.customer_id).name = customer_name
    params = build_template_params(session, connected, order)
    assert params[0] == "Ali Khan" and params[4] == "House 5 Gali 3 Lahore"
    order.shipping_address = "   "
    assert build_template_params(session, connected, order)[4] == "-"


# ---------- automatic start after a Shopify order
def shopify_post(client, payload):
    body = json.dumps(payload).encode()
    sig = base64.b64encode(hmac.new(b"secret", body, hashlib.sha256).digest()).decode()
    return client.post("/webhooks/shopify/orders", content=body,
                       headers={"X-Shopify-Shop-Domain": "demo.myshopify.com", "X-Shopify-Hmac-Sha256": sig})


def test_new_shopify_order_is_confirmed_automatically(client, session, connected, fake):
    r = shopify_post(client, shopify_payload(order_id=11))
    assert r.json()["confirmation_sent"] is True
    order = session.get(Order, r.json()["order_id"])
    assert order.status == "Confirming" and len(fake.templates) == 1


def test_duplicate_order_is_held_for_a_human_and_not_messaged(client, session, connected, fake):
    shopify_post(client, shopify_payload(order_id=11))
    r = shopify_post(client, shopify_payload(order_id=12))
    assert r.json()["confirmation_sent"] is False
    assert session.get(Order, r.json()["order_id"]).status == "Pending"
    assert len(fake.templates) == 1


def test_retried_shopify_webhook_does_not_send_twice(client, session, connected, fake):
    shopify_post(client, shopify_payload(order_id=11))
    again = shopify_post(client, shopify_payload(order_id=11))
    assert again.json()["created"] is False and len(fake.templates) == 1


def test_whatsapp_failure_keeps_the_order_as_new(client, session, connected, monkeypatch):
    monkeypatch.setattr(wa, "messenger_for_store", lambda store: FailingMessenger())
    r = shopify_post(client, shopify_payload(order_id=11))
    assert r.status_code == 200 and r.json()["confirmation_sent"] is False
    assert session.get(Order, r.json()["order_id"]).status == "New"


def test_store_without_whatsapp_just_saves_the_order(client, session, store):
    r = shopify_post(client, shopify_payload(order_id=11))
    assert r.json()["created"] is True and r.json()["confirmation_sent"] is False


# ---------- admin
def test_connect_whatsapp_and_never_return_the_token(client, session, store):
    body = {"phone_number_id": "1234567890", "access_token": "EAAB-secret-token",
            "confirmation_template": "order_confirmation"}
    r = client.post(f"/stores/{store.id}/whatsapp", json=body, headers=H)
    assert r.status_code == 200 and "secret" not in r.text
    session.refresh(store)
    assert store.whatsapp_phone_number_id == "1234567890" and store.template_language == "en"


def test_connect_whatsapp_validation_and_conflicts(client, session, store):
    from tests.conftest import make_store
    other = make_store(session, name="Other", domain="o.myshopify.com", variant_ids=(333, 444))
    body = {"phone_number_id": "1234567890", "access_token": "EAAB-secret-token"}
    assert client.post(f"/stores/{store.id}/whatsapp", json=body, headers=H).status_code == 200
    assert client.post(f"/stores/{other.id}/whatsapp", json=body, headers=H).status_code == 409
    assert client.post(f"/stores/{store.id}/whatsapp", json={**body, "phone_number_id": "abc"}, headers=H).status_code == 422
    assert client.post(f"/stores/{store.id}/whatsapp", json={**body, "confirmation_template": "Bad Name"}, headers=H).status_code == 422
    assert client.post("/stores/999/whatsapp", json=body, headers=H).status_code == 404


def test_send_confirmation_endpoint(client, session, connected, fake, order):
    session.commit()
    r = client.post(f"/orders/{order.id}/send-confirmation", headers=H)
    assert r.status_code == 200 and r.json() == {"status": "Confirming"} and len(fake.templates) == 1
    order.status = "Delivered"
    session.commit()
    assert client.post(f"/orders/{order.id}/send-confirmation", headers=H).status_code == 409
    assert client.post("/orders/999/send-confirmation", headers=H).status_code == 404


def test_send_confirmation_without_whatsapp_or_when_it_fails(client, session, store, order, monkeypatch):
    session.commit()
    assert client.post(f"/orders/{order.id}/send-confirmation", headers=H).status_code == 409
    store.whatsapp_phone_number_id, store.whatsapp_access_token = "PN1", "token-123456"
    store.confirmation_template = "order_confirmation"
    session.commit()
    monkeypatch.setattr(wa, "messenger_for_store", lambda s: FailingMessenger())
    r = client.post(f"/orders/{order.id}/send-confirmation", headers=H)
    assert r.status_code == 502 and "132001" in r.json()["detail"]
    session.refresh(order)
    assert order.status == "New"