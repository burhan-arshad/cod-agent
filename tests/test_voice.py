import httpx

from app.services import whatsapp as wa
from app.services.messaging import FakeMessenger
from app.services.speech import voice_to_text


def fake_client(status=200):
    def handler(request):
        if request.url.host == "api.groq.com":
            return httpx.Response(status, json={"text": " haan confirm "})
        if request.url.path.endswith("/m1"):
            return httpx.Response(200, json={"url": "https://media.example/a"})
        return httpx.Response(200, content=b"audio")
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_voice_note_is_transcribed(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    assert voice_to_text("token", "m1", fake_client()) == "haan confirm"
    assert voice_to_text("token", "m1", fake_client(429)) is None


def test_failed_voice_note_asks_customer_to_type(session, store, monkeypatch):
    bot = FakeMessenger()
    store.whatsapp_phone_number_id = "99"
    session.commit()
    monkeypatch.setattr(wa, "messenger_for_store", lambda s: bot)
    monkeypatch.setattr(wa, "voice_to_text", lambda token, media: None)
    message = {"id": "a1", "from": "923001234567", "type": "audio", "audio": {"id": "m1"}}
    payload = {"entry": [{"changes": [{"field": "messages", "value": {
        "metadata": {"phone_number_id": "99"}, "messages": [message]}}]}]}
    assert wa.process_inbound(session, wa.extract_messages(payload)[0], None)
    assert len(bot.sent) == 1