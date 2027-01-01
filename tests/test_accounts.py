from fastapi.testclient import TestClient

from app.db import get_session
from app.main import app
from tests.conftest import make_store


def test_owner_cannot_reach_another_owners_store(session, monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", "k")
    app.dependency_overrides[get_session] = lambda: session
    try:
        client = TestClient(app)
        store = make_store(session)
        token = client.post("/auth/signup", json={"email": "a@b.co", "password": "password1"}).json()["token"]
        owner = {"Authorization": f"Bearer {token}"}
        store_id = getattr(store, "id", store)
        assert client.get("/stores", headers=owner).json() == []
        assert client.get(f"/stores/{store_id}/orders", headers=owner).status_code == 404
        assert client.get("/admin/accounts", headers=owner).status_code in (403, 404)
        assert client.post("/reminders/run", headers=owner).status_code == 404
        account = client.get("/admin/accounts", headers={"X-Admin-Key": "k"}).json()["accounts"][0]
        client.post(f"/admin/accounts/{account['id']}/stores/{store_id}", headers={"X-Admin-Key": "k"})
        assert client.get(f"/stores/{store_id}/orders", headers=owner).status_code == 200
        client.post(f"/admin/accounts/{account['id']}/suspend", json={"suspended": True}, headers={"X-Admin-Key": "k"})
        assert client.get("/stores", headers=owner).status_code == 401
    finally:
        app.dependency_overrides.clear()
