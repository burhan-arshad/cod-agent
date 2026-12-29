"""WhatsApp Cloud API: sending (WhatsAppMessenger) and receiving (parsing + handling)."""
import logging
import os
from dataclasses import dataclass

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.tables import Order, ProcessedMessage, Store
from app.services.confirmation import start_confirmation
from app.services.llm import LLMClient
from app.services.messaging import Messenger, MessengerError
from app.services.messaging import dev_messenger
from app.services import outbox
from app.services.phone import normalize_phone
from app.services.speech import voice_to_text
from app.services.templates import text as template_text
from app.services.chat_order import handle_incoming

logger = logging.getLogger(__name__)


class WhatsAppMessenger:
    """Sends messages through Meta's Cloud API for ONE store's phone number."""

    def __init__(self, phone_number_id: str, access_token: str, graph_version: str = "v27.0",
                 client: httpx.Client | None = None, timeout: float = 15.0):
        self.phone_number_id = phone_number_id
        self.access_token = access_token
        self.graph_version = graph_version
        self.client = client or httpx.Client()
        self.timeout = timeout

    def _post(self, payload: dict) -> None:
        url = f"https://graph.facebook.com/{self.graph_version}/{self.phone_number_id}/messages"
        try:
            response = self.client.post(
                url, json=payload, timeout=self.timeout,
                headers={"Authorization": f"Bearer {self.access_token}"},
            )
        except httpx.HTTPError as e:
            raise MessengerError(f"Could not reach WhatsApp: {e}") from e
        if response.status_code >= 400:
            try:
                error = response.json()["error"]
                detail = f"{error.get('code')}: {error.get('message')}"
            except (ValueError, KeyError, TypeError):
                detail = f"HTTP {response.status_code}"
            raise MessengerError(detail)

    def send_text(self, phone: str, text: str) -> None:
        self._post({
            "messaging_product": "whatsapp", "recipient_type": "individual",
            "to": phone.lstrip("+"), "type": "text",
            "text": {"preview_url": False, "body": text[:4096]},
        })

    def send_buttons(self, phone: str, text: str, buttons: tuple[str, ...]) -> None:
        if len(text) > 1024:  # WhatsApp limit for a button message
            return self.send_text(phone, text)
        self._post({
            "messaging_product": "whatsapp", "to": phone.lstrip("+"), "type": "interactive",
            "interactive": {"type": "button", "body": {"text": text}, "action": {"buttons": [
                {"type": "reply", "reply": {"id": b.lower(), "title": b}} for b in buttons]}},
        })

    def send_template(self, phone: str, name: str, language: str, params: list[str]) -> None:
        self._post({
            "messaging_product": "whatsapp", "to": phone.lstrip("+"), "type": "template",
            "template": {
                "name": name,
                "language": {"code": language},
                "components": [
                    {"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}
                ],
            },
        })


def messenger_for_store(store: Store) -> Messenger | None:
    """A real WhatsApp sender if the store has connected its number, otherwise None."""
    if os.getenv("APP_ENV") == "dev" and os.getenv("DEV_FAKE_WHATSAPP") == "1":
        return dev_messenger  # nothing leaves this computer
    if not (store.whatsapp_phone_number_id and store.whatsapp_access_token):
        return None
    return WhatsAppMessenger(
        store.whatsapp_phone_number_id, store.whatsapp_access_token,
        os.getenv("WHATSAPP_GRAPH_VERSION", "v27.0"),
    )


@dataclass(frozen=True)
class InboundMessage:
    phone_number_id: str
    from_phone: str
    message_id: str
    text: str
    audio_id: str = ""


def _message_text(message: dict) -> str:
    kind = message.get("type")
    if kind == "text":
        return (message.get("text") or {}).get("body", "")
    if kind == "button":  # tap on a template quick-reply button
        button = message.get("button") or {}
        return button.get("text") or button.get("payload") or ""
    if kind == "interactive":
        interactive = message.get("interactive") or {}
        reply = interactive.get("button_reply") or interactive.get("list_reply") or {}
        return reply.get("title") or reply.get("id") or ""
    return ""  # image, audio, ... : the bot will answer with its help text


def extract_messages(payload: dict) -> list[InboundMessage]:
    """Pull customer messages out of Meta's nested payload. Status updates are ignored."""
    result = []
    for entry in payload.get("entry") or []:
        for change in (entry.get("changes") or []) if isinstance(entry, dict) else []:
            if not isinstance(change, dict) or change.get("field") != "messages":
                continue
            value = change.get("value") or {}
            phone_number_id = str((value.get("metadata") or {}).get("phone_number_id") or "")
            for message in value.get("messages") or []:
                if not isinstance(message, dict):
                    continue
                message_id, sender = message.get("id"), message.get("from")
                if phone_number_id and message_id and sender:
                    result.append(InboundMessage(phone_number_id, str(sender), str(message_id),
                                                 _message_text(message),
                                                 str((message.get("audio") or {}).get("id") or "")))
    return result


def process_inbound(session: Session, message: InboundMessage, llm: LLMClient | None) -> bool:
    """Handle one customer message. Returns True if it was handled now."""
    store = session.scalar(select(Store).where(Store.whatsapp_phone_number_id == message.phone_number_id))
    if store is None:
        return False
    messenger = messenger_for_store(store)
    if messenger is None:
        return False

    session.add(ProcessedMessage(id=message.message_id, store_id=store.id))
    try:
        session.flush()
    except IntegrityError:  # Meta sent the same message again
        session.rollback()
        return False
    try:
        phone = normalize_phone("+" + message.from_phone.lstrip("+"), store.default_country)
        outbox.record(session, store.id, phone, "in", "")  # opens the 24h window
        session.flush()
    except ValueError:
        pass
    body = message.text
    try:
        if message.audio_id:
            body = voice_to_text(store.whatsapp_access_token, message.audio_id)
            if body is None:
                outbox.LoggingMessenger(messenger, session, store.id).send_text(
                    message.from_phone, template_text(store, "voice_failed"))
                session.commit()
                return True
        handle_incoming(session, store, message.from_phone, body, messenger, llm)
    except MessengerError as e:
        # State changes stay; only the reply was lost. Never log the customer's text.
        logger.warning("Reply to message %s failed: %s", message.message_id, e)
    session.commit()
    return True


def try_start_confirmation(session: Session, order: Order, messenger: Messenger) -> bool:
    """Send the confirmation. If WhatsApp refuses, the order simply stays New (not lost)."""
    try:
        status = start_confirmation(session, order, messenger)
        session.commit()
        return status != "manual"
    except MessengerError as e:
        session.rollback()
        logger.warning("Confirmation for order %s not sent: %s", order.id, e)
        return False

def auto_confirm(session: Session, store: Store, order: Order, created: bool) -> bool:
    """A new clean order of a store with WhatsApp connected gets its confirmation straight away."""
    if not created or order.status != "New":
        return False
    messenger = messenger_for_store(store)
    if messenger is None:
        return False
    return try_start_confirmation(session, order, messenger)