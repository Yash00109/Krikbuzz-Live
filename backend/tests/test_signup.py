import asyncio
import hashlib
import os
from uuid import uuid4

import asyncpg
import httpx
import pytest

from backend.app.main import app


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="requires migrated local PostgreSQL")
def test_signup_against_postgres(monkeypatch):
    url = os.environ["TEST_DATABASE_URL"]
    monkeypatch.setenv("DATABASE_URL", url)

    async def run():
        email = f"phase5-{uuid4().hex}@example.org"
        payload = {"name": " Cricket Fan ", "email": email, "password": "test-only-password"}
        conn = await asyncpg.connect(url)
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://test") as client:
                for invalid in ({"role": "admin"}, {"name": " "}, {"email": "invalid"}, {"password": "short"}):
                    response = await client.post("/api/auth/signup", json=payload | invalid)
                    assert response.status_code == 422
                    assert payload["password"] not in response.text
                responses = await asyncio.gather(
                    client.post("/api/auth/signup", json=payload),
                    client.post("/api/auth/signup", json=payload | {"email": email.upper()}),
                )
            assert sorted(r.status_code for r in responses) == [201, 409]
            body = next(r.json() for r in responses if r.status_code == 201)
            row = await conn.fetchrow("SELECT * FROM users WHERE email=$1", email)
            assert set(body) == {"user", "token"}
            assert body["user"] == {"id": row["id"], "email": email, "name": "Cricket Fan", "role": "fan"}
            algorithm, n, r, p, salt, digest = row["password_hash"].split("$")
            assert algorithm == "scrypt"
            assert hashlib.scrypt(payload["password"].encode(), salt=bytes.fromhex(salt),
                                  n=int(n), r=int(r), p=int(p), dklen=32,
                                  maxmem=64 * 1024**2).hex() == digest
            assert await conn.fetchval(
                """SELECT count(*) FROM auth_sessions
                   WHERE user_id=$1 AND token_digest=$2 AND expires_at > now()""",
                row["id"], hashlib.sha256(body["token"].encode()).digest(),
            ) == 1
        finally:
            await conn.execute("DELETE FROM users WHERE email=$1", email)
            await conn.close()

    asyncio.run(run())
