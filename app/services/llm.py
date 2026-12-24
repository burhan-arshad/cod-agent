import os
from typing import Protocol

import httpx


class LLMError(Exception):
    pass


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class OpenAICompatClient:
    """Works with Groq, Gemini (OpenAI-compatible endpoint) and similar providers."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 15.0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def complete(self, system: str, user: str) -> str:
        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "temperature": 0,
                    "max_tokens": 200,
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
            raise LLMError(str(e)) from e


class FallbackLLM:
    """Tries providers in order; moves on when one fails or is rate limited."""

    def __init__(self, clients: list[LLMClient]):
        self.clients = clients

    def complete(self, system: str, user: str) -> str:
        for client in self.clients:
            try:
                return client.complete(system, user)
            except LLMError:
                continue
        raise LLMError("All LLM providers failed")


def llm_from_env() -> LLMClient | None:
    clients: list[LLMClient] = []
    if key := os.getenv("GROQ_API_KEY"):
        clients.append(
            OpenAICompatClient(
                "https://api.groq.com/openai/v1",
                key,
                os.getenv("GROQ_MODEL", "llama-3.1-8b-instant"),
            )
        )
    if (key := os.getenv("GEMINI_API_KEY")) and (model := os.getenv("GEMINI_MODEL")):
        clients.append(
            OpenAICompatClient(
                "https://generativelanguage.googleapis.com/v1beta/openai", key, model
            )
        )
    return FallbackLLM(clients) if clients else None