import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.db import get_session
from app.main import app
from app.models.tables import Store
from app.services import secrets_box
from app.services.rate_limit import FailureLimiter, admin_limiter, agent_limiter
from scripts.check_secrets import Finding, check_paths, scan_text
from scripts.encrypt_existing import encrypt_all
from tests.conftest import make_store

ADMIN = {"X-Admin-Key": "adminkey"}


# ---------- secrets_box
def test_encrypt_round_trip_and_the_text_is_hidden():
    stored = secrets_box.encrypt("my-secret-token")
    assert stored.startswith("enc1:") and "my-secret-token" not in stored
    assert secrets_box.decrypt(stored) == "my-secret-token"


def test_same_secret_encrypts_differently_each_time():
    assert secrets_box.encrypt("abc") != secrets_box.encrypt("abc")


def test_old_plaintext_rows_are_still_readable():
    assert secrets_box.decrypt("old-plain-secret") == "old-plain-secret"
    assert not secrets_box.is_encrypted("old-plain-secret")


def test_missing_or_bad_key_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("SECRETS_ENCRYPTION_KEY")
    with pytest.raises(RuntimeError, match="SECRETS_ENCRYPTION_KEY is not set"):
        secrets_box.encrypt("x")
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", "not-a-key")
    with pytest.raises(RuntimeError, match="not a valid key"):
        secrets_box.encrypt("x")


def test_wrong_key_cannot_decrypt(monkeypatch):
    stored = secrets_box.encrypt("hello")
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", Fernet.generate_key().decode())
    with pytest.raises(RuntimeError, match="Cannot decrypt"):
        secrets_box.decrypt(stored)


def test_key_rotation_new_key_encrypts_old_key_still_reads(monkeypatch):
    old = Fernet.generate_key().decode()
    new = Fernet.generate_key().decode()
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", old)
    stored_with_old = secrets_box.encrypt("hello")
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", f"{new},{old}")
    assert secrets_box.decrypt(stored_with_old) == "hello"          # old data still readable
    stored_with_new = secrets_box.encrypt("hello")
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", new)               # old key dropped
    assert secrets_box.decrypt(stored_with_new) == "hello"


# ---------- the database column
def raw_secrets(session, store_id):
    return session.execute(
        text("select shopify_webhook_secret, whatsapp_access_token from stores where id = :i"), {"i": store_id}
    ).one()


def test_database_holds_ciphertext_but_the_app_sees_plaintext(session, store):
    store.whatsapp_access_token = "EAAB-real-looking-token"
    session.commit()
    shopify_raw, whatsapp_raw = raw_secrets(session, store.id)
    assert shopify_raw.startswith("enc1:") and "secret" not in shopify_raw
    assert whatsapp_raw.startswith("enc1:") and "EAAB" not in whatsapp_raw
    session.expire_all()
    loaded = session.get(Store, store.id)
    assert loaded.shopify_webhook_secret == "secret"
    assert loaded.whatsapp_access_token == "EAAB-real-looking-token"


def test_empty_secrets_stay_empty(session):
    bare = Store(name="Bare")
    session.add(bare)
    session.commit()
    assert raw_secrets(session, bare.id) == (None, None)
    assert session.get(Store, bare.id).whatsapp_access_token is None


# ---------- scripts/encrypt_existing.py
def test_encrypt_existing_fixes_old_plaintext_rows(session, store):
    session.execute(text("update stores set shopify_webhook_secret = 'plain-one', whatsapp_access_token = 'plain-two'"))
    session.commit()
    result = encrypt_all(session)
    assert result == {"rewritten": 2, "were_plaintext": 2}
    shopify_raw, whatsapp_raw = raw_secrets(session, store.id)
    assert shopify_raw.startswith("enc1:") and whatsapp_raw.startswith("enc1:")
    session.expire_all()
    assert session.get(Store, store.id).shopify_webhook_secret == "plain-one"
    assert encrypt_all(session)["were_plaintext"] == 0


def test_encrypt_existing_also_rotates_to_the_new_key(session, store, monkeypatch):
    old = Fernet.generate_key().decode()
    new = Fernet.generate_key().decode()
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", old)
    session.execute(text("update stores set shopify_webhook_secret = 'x'"))
    store.whatsapp_access_token = "token-abcdefg"
    session.commit()
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", f"{new},{old}")
    encrypt_all(session)
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", new)  # the old key is gone
    session.expire_all()
    assert session.get(Store, store.id).whatsapp_access_token == "token-abcdefg"


def test_app_refuses_to_start_without_the_key(monkeypatch):
    monkeypatch.delenv("SECRETS_ENCRYPTION_KEY")
    with pytest.raises(RuntimeError, match="SECRETS_ENCRYPTION_KEY"):
        with TestClient(app):
            pass


# ---------- rate limiting
class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_limiter_blocks_after_too_many_failures_and_unblocks_later():
    clock = Clock()
    limiter = FailureLimiter(max_failures=3, window_seconds=60, clock=clock)
    for _ in range(3):
        assert limiter.blocked_for("1.1.1.1") == 0
        limiter.record_failure("1.1.1.1")
    assert 0 < limiter.blocked_for("1.1.1.1") <= 61
    assert limiter.blocked_for("2.2.2.2") == 0          # other clients are not affected
    clock.now += 61
    assert limiter.blocked_for("1.1.1.1") == 0          # the window has passed


def test_limiter_success_resets_the_counter():
    limiter = FailureLimiter(max_failures=3, window_seconds=60, clock=Clock())
    limiter.record_failure("ip")
    limiter.record_failure("ip")
    limiter.reset("ip")
    limiter.record_failure("ip")
    assert limiter.blocked_for("ip") == 0


@pytest.fixture
def client(session, monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", "adminkey")
    monkeypatch.setattr(admin_limiter, "max_failures", 3)
    monkeypatch.setattr(agent_limiter, "max_failures", 3)
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_admin_guessing_is_blocked_even_for_the_right_key(client):
    for _ in range(3):
        assert client.get("/stores", headers={"X-Admin-Key": "wrong"}).status_code == 401
    blocked = client.get("/stores", headers=ADMIN)
    assert blocked.status_code == 429 and int(blocked.headers["Retry-After"]) > 0


def test_a_correct_key_resets_the_failures(client):
    for _ in range(2):
        client.get("/stores", headers={"X-Admin-Key": "wrong"})
    assert client.get("/stores", headers=ADMIN).status_code == 200
    for _ in range(2):
        client.get("/stores", headers={"X-Admin-Key": "wrong"})
    assert client.get("/stores", headers=ADMIN).status_code == 200


def test_another_address_is_not_blocked(client, session):
    for _ in range(3):
        client.get("/stores", headers={"X-Admin-Key": "wrong"})
    other = TestClient(app, client=("9.9.9.9", 5000))
    assert other.get("/stores", headers=ADMIN).status_code == 200


def test_forwarded_header_is_ignored_unless_a_proxy_is_trusted(client, monkeypatch):
    for _ in range(3):
        client.get("/stores", headers={"X-Admin-Key": "wrong", "X-Forwarded-For": "5.5.5.5"})
    # An attacker cannot dodge the block by changing a header:
    assert client.get("/stores", headers={**ADMIN, "X-Forwarded-For": "6.6.6.6"}).status_code == 429
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "1")
    assert client.get("/stores", headers={**ADMIN, "X-Forwarded-For": "6.6.6.6"}).status_code == 200


def test_agent_key_guessing_is_blocked_too(client, session, store):
    for _ in range(3):
        assert client.get("/agent/catalog", headers={"X-Agent-Key": "cvk_wrong"}).status_code == 401
    assert client.get("/agent/catalog", headers={"X-Agent-Key": "cvk_wrong"}).status_code == 429


# ---------- scripts/check_secrets.py
FAKE = {
    "Groq API key": "gsk_" + "a1B2c3D4e5F6g7H8i9J0k1L2",
    "Google API key": "AIza" + "x" * 35,
    "Meta access token": "EAA" + "b" * 50,
    "Agent key": "cvk_" + "c" * 40,
    "Private key": "-----BEGIN RSA PRIVATE KEY-----",
    "Encryption key": "k" * 43 + "=",
    "Hard-coded secret": 'api_key = "abcdefghijklmnop"',
}


@pytest.mark.parametrize("rule", list(FAKE))
def test_scanner_finds_each_kind_of_secret(rule):
    found = scan_text(f"x = 1\nvalue = {FAKE[rule]}\n" if rule != "Hard-coded secret" else FAKE[rule], "app/x.py")
    assert [f.rule for f in found] == [rule] and found[0].path == "app/x.py"


def test_scanner_ignores_normal_code_and_marked_lines():
    code = (
        'expected = os.getenv("ADMIN_API_KEY", "")\n'
        "token: str = Field(min_length=10)\n"
        "SECRETS_ENCRYPTION_KEY=\n"
        'api_key = "abcdefghijklmnop"  # noqa: secrets\n'
    )
    assert scan_text(code) == []


def test_scanner_flags_env_and_database_files_and_skips_tests_and_example(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "app").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / ".env").write_text("A=1")
    (tmp_path / "cod_agent.db").write_text("x")
    (tmp_path / ".env.example").write_text('TOKEN = "abcdefghijklmnop"')
    (tmp_path / "tests" / "t.py").write_text('token = "abcdefghijklmnop"')
    (tmp_path / "app" / "leak.py").write_text('password = "abcdefghijklmnop"')
    (tmp_path / "app" / "ok.py").write_text("print('hi')")
    findings = check_paths([".env", "cod_agent.db", ".env.example", "tests/t.py", "app/leak.py", "app/ok.py"])
    assert [(f.path, f.rule) for f in findings] == [
        (".env", "File must never be committed"),
        ("cod_agent.db", "File must never be committed"),
        ("app/leak.py", "Hard-coded secret"),
    ]