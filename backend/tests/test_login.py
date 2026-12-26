import asyncio
import hashlib
import os
from uuid import uuid4

import asyncpg
import httpx
import pytest

from backend.app.main import app


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="requires migrated local PostgreSQL")
def test_login_contract_and_sessions(monkeypatch):
    url = os.environ["TEST_DATABASE_URL"]
    monkeypatch.setenv("DATABASE_URL", url)

    async def run():
        email = f"login-{uuid4().hex}@example.org"
        credentials = {"email": email, "password": " Match-day secret "}
        conn = await asyncpg.connect(url)
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://test") as client:
                signup = await client.post("/api/auth/signup", json=credentials | {"name": "Fan"})
                assert signup.status_code == 201
                new_user = signup.json()
                for invalid in ({"password": credentials["password"].strip()},
                                {"email": f"unknown-{uuid4().hex}@example.org"}):
                    failure = await client.post("/api/auth/login", json=credentials | invalid)
                    assert failure.status_code == 401
                    assert failure.json() == {"detail": "Invalid email or password"}
                login = await client.post("/api/auth/login", json=credentials | {"email": email.upper()})
                assert login.status_code == 200
                session = login.json()

            user_id = new_user["user"]["id"]
            assert set(session) == {"token", "user"}
            assert session["user"] == {"id": user_id, "email": email, "name": "Fan", "role": "fan"}
            assert session["token"] and session["token"] != new_user["token"]
            assert await conn.fetchval("SELECT count(*) FROM auth_sessions WHERE user_id=$1", user_id) == 2

            # Exercise the existing database acceptance rule without introducing a protected route.
            lookup = "SELECT user_id FROM auth_sessions WHERE token_digest=$1 AND expires_at > now()"
            signup_digest = hashlib.sha256(new_user["token"].encode()).digest()
            login_digest = hashlib.sha256(session["token"].encode()).digest()
            assert await conn.fetchval(lookup, signup_digest) == user_id
            assert await conn.fetchval(lookup, login_digest) == user_id
            assert await conn.fetchval(lookup, hashlib.sha256(b"unissued token").digest()) is None
            assert await conn.fetchval(
                """SELECT expires_at BETWEEN now() + interval '23 hours 59 minutes'
                                         AND now() + interval '24 hours'
                   FROM auth_sessions WHERE token_digest=$1""", login_digest
            )
            await conn.execute("UPDATE auth_sessions SET expires_at=now() WHERE token_digest=$1", login_digest)
            assert await conn.fetchval(lookup, login_digest) is None
            assert await conn.fetchval(lookup, signup_digest) == user_id
        finally:
            await conn.execute("DELETE FROM users WHERE email=$1", email)
            await conn.close()

    asyncio.run(run())
