
import os
from typing import Protocol
import time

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
            for attempt in range(3):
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
                        "max_tokens": 1000,  # reasoning models spend part of this before answering
                        **({"reasoning_effort": "low"} if "gpt-oss" in self.model else {}),
                    },
                    timeout=self.timeout,
                )
                if response.status_code != 429 or attempt == 2:
                    break
                wait = float(response.headers.get("retry-after", 2 ** attempt))
                if wait > 5:  # do not keep the webhook waiting
                    break
                time.sleep(wait)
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
                os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            )
        )
    return FallbackLLM(clients) if clients else None
