"""Encrypts secrets we must keep (Shopify webhook secret, WhatsApp token) before they reach the database.

The master key lives only in the environment (SECRETS_ENCRYPTION_KEY), never in the database,
so a stolen database alone reveals nothing. Several keys can be listed (comma separated):
the FIRST encrypts, all of them can decrypt. That is how a key is rotated.
"""
import os

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

PREFIX = "enc1:"
HOW_TO_MAKE_A_KEY = 'python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'


def _fernet() -> MultiFernet:
    keys = [k.strip() for k in os.getenv("SECRETS_ENCRYPTION_KEY", "").split(",") if k.strip()]
    if not keys:
        raise RuntimeError(f"SECRETS_ENCRYPTION_KEY is not set. Make one with: {HOW_TO_MAKE_A_KEY}")
    try:
        return MultiFernet([Fernet(k) for k in keys])
    except ValueError as e:
        raise RuntimeError("SECRETS_ENCRYPTION_KEY is not a valid key (use the command above)") from e


def check_ready() -> None:
    """Called at startup: better to refuse to start than to fail on the first customer."""
    _fernet()


def is_encrypted(stored: str) -> bool:
    return stored.startswith(PREFIX)


def encrypt(plain: str) -> str:
    return PREFIX + _fernet().encrypt(plain.encode()).decode()


def decrypt(stored: str) -> str:
    if not is_encrypted(stored):
        return stored  # a row from before encryption existed; scripts/encrypt_existing.py fixes it
    try:
        return _fernet().decrypt(stored[len(PREFIX):].encode()).decode()
    except InvalidToken:
        raise RuntimeError("Cannot decrypt a stored secret. Is SECRETS_ENCRYPTION_KEY the right one?")