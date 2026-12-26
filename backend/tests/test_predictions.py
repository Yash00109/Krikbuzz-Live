import asyncio
import os
from contextlib import asynccontextmanager
from uuid import uuid4

import asyncpg
import httpx
import pytest

from backend.app.balls import record_ball
from backend.app.main import app
from backend.tests.test_simulator import simulation_match


pytestmark = pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="requires migrated PostgreSQL")
PREDICTION = {"innings": 1, "over": 1, "bucket": "0-5"}


@asynccontextmanager
async def fan_session(client, conn):
    response = await client.post(
        "/api/auth/signup",
        json={"email": f"prediction-{uuid4().hex}@example.com", "name": "Fan", "password": "test-password"},
    )
    assert response.status_code == 201
    data = response.json()
    user_id = data["user"]["id"]
    try:
        yield {"Authorization": f"Bearer {data['token']}"}, user_id
    finally:
        await conn.execute("DELETE FROM public.users WHERE id=$1", user_id)


def test_prediction_validation_and_current_cycle(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])

    async def run():
        async with simulation_match() as (conn, match_id), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client, fan_session(client, conn) as (headers, user_id):
            path = f"/api/matches/{match_id}/predictions"
            assert (await client.post(path, json=PREDICTION)).status_code == 401
            for invalid in ({"bucket": "0-6"}, {"over": 0}, {"innings": "1"}, {"cycle_id": 2}):
                assert (await client.post(path, headers=headers, json=PREDICTION | invalid)).status_code == 422
            for ineligible in ({"over": 2}, {"innings": 2}):
                assert (await client.post(path, headers=headers, json=PREDICTION | ineligible)).status_code == 409
            assert (await client.post(
                f"/api/matches/missing-{uuid4().hex}/predictions", headers=headers, json=PREDICTION
            )).status_code == 404

            for _ in range(2):
                await record_ball(
                    conn, match_id=match_id, cycle_id=1, innings=2, over_number=1,
                    batter="Away", bowler="Home", batter_runs=0, is_legal=True, is_wicket=True,
                )
            response = await client.post(path, headers=headers, json=PREDICTION | {"bucket": "11+"})
            assert response.status_code == 201
            receipt = response.json()
            assert receipt == {
                "id": receipt["id"], "match_id": match_id, "cycle_id": 2,
                "innings": 1, "over": 1, "bucket": "11+",
            }
            assert await conn.fetchval("SELECT user_id FROM public.predictions WHERE id=$1", receipt["id"]) == user_id

    asyncio.run(run())


def test_simultaneous_duplicate_predictions_only_store_one(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])

    async def run():
        async with simulation_match() as (conn, match_id), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client, fan_session(client, conn) as (headers, user_id):
            path = f"/api/matches/{match_id}/predictions"
            responses = await asyncio.gather(*(
                client.post(path, headers=headers, json=PREDICTION) for _ in range(2)
            ))
            assert sorted(response.status_code for response in responses) == [201, 409]
            assert await conn.fetchval(
                "SELECT count(*) FROM public.predictions WHERE match_id=$1 AND user_id=$2",
                match_id, user_id,
            ) == 1

    asyncio.run(run())


def test_prediction_waits_for_first_illegal_delivery_then_rejects(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])

    async def run():
        async with simulation_match() as (writer, match_id), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client, fan_session(client, writer) as (headers, _):
            path = f"/api/matches/{match_id}/predictions"
            late = None
            observer = await asyncpg.connect(os.environ["TEST_DATABASE_URL"])
            try:
                async with writer.transaction():
                    await record_ball(
                        writer, match_id=match_id, cycle_id=1, innings=1, over_number=1,
                        batter="A", bowler="B", batter_runs=0, extra_runs=1, extra_type="wide",
                        is_legal=False, is_wicket=False,
                    )
                    late = asyncio.create_task(client.post(path, headers=headers, json=PREDICTION))
                    async with asyncio.timeout(3):
                        while not await observer.fetchval(
                            """
                            SELECT EXISTS (
                                SELECT 1 FROM pg_stat_activity
                                WHERE datname=current_database() AND $1=ANY(pg_blocking_pids(pid))
                            )
                            """,
                            writer.get_server_pid(),
                        ):
                            await asyncio.sleep(0.02)
                assert (await late).status_code == 409
                assert (await client.post(
                    path, headers=headers, json=PREDICTION | {"over": 2},
                )).status_code == 201
                assert await writer.fetchval(
                    "SELECT count(*) FROM public.predictions WHERE match_id=$1 AND over_number=1", match_id
                ) == 0
            finally:
                if late is not None:
                    await asyncio.gather(late, return_exceptions=True)
                await observer.close()

    asyncio.run(run())
