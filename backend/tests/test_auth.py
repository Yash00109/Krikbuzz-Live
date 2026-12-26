import asyncio
import hashlib
import os
from uuid import uuid4

import asyncpg
import httpx
import pytest

from backend.app.main import app


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="requires migrated local PostgreSQL")
def test_auth_me_and_protected_routes(monkeypatch):
    url = os.environ["TEST_DATABASE_URL"]
    monkeypatch.setenv("DATABASE_URL", url)

    async def run():
        fan_email = f"fan-{uuid4().hex}@example.org"
        admin_email = f"admin-{uuid4().hex}@example.org"
        match_id = f"auth-test-{uuid4().hex}"
        conn = await asyncpg.connect(url)
        try:
            await conn.execute("INSERT INTO public.matches (id, name) VALUES ($1, 'Auth Test')", match_id)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                async def signup(email):
                    response = await client.post(
                        "/api/auth/signup",
                        json={"email": email, "password": "password123", "name": "Test User"},
                    )
                    assert response.status_code == 201
                    return response.json()

                fan = await signup(fan_email)
                admin = await signup(admin_email)
                await conn.execute("UPDATE users SET role='admin' WHERE email=$1", admin_email)

                fan_headers = {"Authorization": f"Bearer {fan['token']}"}
                admin_headers = {"Authorization": f"Bearer {admin['token']}"}
                me_path = "/api/auth/me"
                prediction_path = f"/api/matches/{match_id}/predictions"
                simulation_path = f"/api/matches/{match_id}/simulate"

                for session, headers, role in ((fan, fan_headers, "fan"), (admin, admin_headers, "admin")):
                    response = await client.get(me_path, headers=headers)
                    assert response.status_code == 200
                    assert response.json() == session["user"] | {"role": role}

                prediction = {"innings": 1, "over": 1, "bucket": "0-5"}
                assert (await client.post(prediction_path, headers=fan_headers, json=prediction)).status_code == 201
                assert (await client.post(simulation_path, headers=fan_headers)).status_code == 403
                simulated = await client.post(simulation_path, headers=admin_headers)
                assert simulated.status_code == 200
                assert simulated.json()["match_id"] == match_id
                assert simulated.json()["seq"] == 1
                history = await client.get(f"/api/matches/{match_id}/balls")
                assert history.json() == {"balls": [simulated.json()]}
                unknown_path = f"/api/matches/missing-{uuid4().hex}/simulate"
                assert (await client.post(unknown_path, headers=admin_headers)).status_code == 404
                assert (await client.post(prediction_path, headers=admin_headers, json=prediction)).status_code == 403

                for headers in ({}, {"Authorization": "Basic credentials"}, {"Authorization": "Bearer unissued"}):
                    response = await client.get(me_path, headers=headers)
                    assert response.status_code == 401
                    assert response.headers["WWW-Authenticate"] == "Bearer"
                assert (await client.post(prediction_path, json=prediction)).status_code == 401
                assert (await client.post(simulation_path)).status_code == 401

                await conn.execute(
                    "UPDATE auth_sessions SET expires_at=now() WHERE token_digest=$1",
                    hashlib.sha256(fan["token"].encode()).digest(),
                )
                assert (await client.get(me_path, headers=fan_headers)).status_code == 401
        finally:
            await conn.execute("DELETE FROM users WHERE email IN ($1, $2)", fan_email, admin_email)
            await conn.execute("DELETE FROM public.balls WHERE match_id=$1", match_id)
            await conn.execute("DELETE FROM public.match_ball_sequences WHERE match_id=$1", match_id)
            await conn.execute("DELETE FROM public.matches WHERE id=$1", match_id)
            await conn.close()

    asyncio.run(run())
