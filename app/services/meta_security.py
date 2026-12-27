import hashlib
import hmac


def verify_meta_signature(body: bytes, header: str, secret: str) -> bool:
    """Meta signs the raw body with the app secret: header is 'sha256=<hex digest>'."""
    if not secret or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    received = header[len("sha256="):]
    return hmac.compare_digest(expected.encode(), received.encode())