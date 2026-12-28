import httpx

from app.services import llm
from app.services.confirmation import parse_intent, start_confirmation
from app.services.messaging import FakeMessenger
from app.services.orders import call_queue


def test_button_titles_are_understood():
    assert (parse_intent("Confirm"), parse_intent("Cancel")) == ("confirm", "cancel")


def test_silent_order_reaches_call_queue(session, store, order, monkeypatch):
    start_confirmation(session, order, FakeMessenger())
    session.commit()
    assert call_queue(session, store.id) == []
    monkeypatch.setenv("NO_REPLY_HOURS", "0")
    assert call_queue(session, store.id) == [order]


def test_429_is_retried(monkeypatch):
    request = httpx.Request("POST", "http://x")
    replies = [httpx.Response(429, headers={"retry-after": "0"}, request=request),
               httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]}, request=request)]
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: replies.pop(0))
    assert llm.OpenAICompatClient("http://x", "k", "m").complete("s", "u") == "ok"