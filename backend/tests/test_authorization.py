import asyncio
import hashlib
import os
import secrets
from uuid import uuid4

import asyncpg
import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app


def assert_unauthorized(response):
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert set(response.json()) == {"detail"}


@pytest.mark.parametrize("values", [
    [], [""], ["Basic abc"], ["Bearer"], ["Bearer "],
    ["Bearer not a token"], ["Bearer a,b"], ["Bearer " + "a" * 43] * 2,
])
def test_rejects_missing_or_malformed_header(values):
    client = TestClient(app)
    assert_unauthorized(client.get("/api/auth/me", headers=[("Authorization", v) for v in values]))


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="requires migrated local PostgreSQL")
def test_postgres_bearer_authorization(monkeypatch):
    url = os.environ["TEST_DATABASE_URL"]
    monkeypatch.setenv("DATABASE_URL", url)

    async def run():
        email = f"authz-{uuid4().hex}@example.org"
        credentials = {"email": email, "password": "local test password"}
        conn = await asyncpg.connect(url)
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://test") as client:
                signup = await client.post("/api/auth/signup", json=credentials | {"name": "Supporter"})
                assert signup.status_code == 201
                session = signup.json()
                user = session["user"]
                assert set(user) == {"id", "name", "email", "role"}
                assert user["role"] == "fan"
                headers = {"Authorization": f"bearer {session['token']}"}
                assert (await client.get("/api/auth/me", headers=headers)).json() == user
                duplicate = list(headers.items()) * 2
                assert_unauthorized(await client.get("/api/auth/me", headers=duplicate))
                denied = await client.post("/api/matches/demo/simulate?role=admin", json={"role": "admin"},
                                           headers=headers | {"X-Role": "admin"})
                assert denied.status_code == 403
                assert denied.json() == {"detail": "Admin access required"}
                assert_unauthorized(await client.get("/api/auth/me", headers={
                    "Authorization": f"Bearer {secrets.token_urlsafe(32)}"
                }))
                await conn.execute("UPDATE auth_sessions SET expires_at=now() WHERE token_digest=$1",
                                   hashlib.sha256(session["token"].encode()).digest())
                assert_unauthorized(await client.get("/api/auth/me", headers=headers))

                # Provision only this disposable fixture via the database.
                await conn.execute("UPDATE users SET role='admin' WHERE id=$1", user["id"])
                login = await client.post("/api/auth/login", json=credentials)
                assert login.status_code == 200
                headers = {"Authorization": f"Bearer {login.json()['token']}"}
                allowed = await client.get("/api/auth/me", headers=headers)
                assert allowed.status_code == 200
                assert allowed.json() == user | {"role": "admin"}
                await conn.execute("UPDATE users SET role='fan' WHERE id=$1", user["id"])
                assert (await client.post("/api/matches/demo/simulate", headers=headers)).status_code == 403
        finally:
            await conn.execute("DELETE FROM users WHERE email=$1", email)
            await conn.close()

    asyncio.run(run())
