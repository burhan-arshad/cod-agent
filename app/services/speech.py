"""WhatsApp voice note -> text (Groq Whisper). The audio is never saved to disk."""
import logging
import os

import httpx

logger = logging.getLogger(__name__)

GRAPH = "https://graph.facebook.com/v27.0"
GROQ = "https://api.groq.com/openai/v1/audio/transcriptions"
MAX_BYTES = 25 * 1024 * 1024  # Groq free tier limit


def voice_to_text(access_token: str | None, media_id: str, client: httpx.Client | None = None) -> str | None:
    """Returns None if it cannot be transcribed (no key, rate limit, network, bad file)."""
    key = os.getenv("GROQ_API_KEY")
    if not key or not access_token:
        return None
    client = client or httpx.Client(timeout=30)
    meta_auth = {"Authorization": f"Bearer {access_token}"}
    try:
        info = client.get(f"{GRAPH}/{media_id}", headers=meta_auth)
        info.raise_for_status()
        audio = client.get(info.json()["url"], headers=meta_auth)
        audio.raise_for_status()
        if len(audio.content) > MAX_BYTES:
            return None
        response = client.post(
            GROQ, headers={"Authorization": f"Bearer {key}"},
            data={"model": os.getenv("GROQ_STT_MODEL", "whisper-large-v3")},
            files={"file": ("voice.ogg", audio.content, "audio/ogg")},
        )
        response.raise_for_status()
        return response.json()["text"].strip() or None
    except (httpx.HTTPError, KeyError, ValueError) as e:
        logger.warning("Voice note %s not transcribed: %s", media_id, type(e).__name__)
        return None