"""API keys for the WhatsApp order agent. We store only a hash, so a database leak leaks no keys."""
import hashlib
import secrets


def new_agent_key() -> str:
    return "cvk_" + secrets.token_urlsafe(32)


def hash_agent_key(key: str) -> str:
    # The key is long and random, so a plain SHA-256 is enough (passwords would need a slow hash).
    return hashlib.sha256(key.encode()).hexdigest()