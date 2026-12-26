import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import asyncpg
import pytest

from backend.app import simulator
from backend.app.predictions import PredictionRequest, create_prediction
from backend.app.settlement import settle_over
from backend.tests.test_simulator import simulation_match


pytestmark = pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="requires migrated PostgreSQL")
BUCKETS = ("0-5", "6-10", "11+")


@asynccontextmanager
async def scoring_fans(conn, count):
    ids = []
    try:
        for _ in range(count):
            ids.append(await conn.fetchval(
                "INSERT INTO public.users (email, name, password_hash) VALUES ($1, 'Fan', 'fixture') RETURNING id",
                f"scoring-{uuid4().hex}@example.com",
            ))
        yield ids
    finally:
        await conn.execute("DELETE FROM public.users WHERE id=ANY($1::bigint[])", ids)


async def results(conn, match_id):
    return await conn.fetch(
        "SELECT over_number, bucket, actual_bucket, points, settled_at "
        "FROM public.predictions WHERE match_id=$1 ORDER BY over_number, id",
        match_id,
    )


@pytest.mark.parametrize(("deliveries", "actual", "points"), [
    ([1, 1, 1, 1, 1, 0], "0-5", [10, 3, 0]),
    (["wide", 1, 1, 1, 1, 1, 0], "6-10", [3, 10, 3]),
    (["wide", 4, 4, 1, 1, 0, 0], "11+", [0, 3, 10]),
])
def test_all_prediction_buckets_including_extras_and_concurrent_retries(
    monkeypatch, deliveries, actual, points
):
    outcomes = iter(deliveries)
    monkeypatch.setattr(simulator.random, "choice", lambda _: next(outcomes))

    async def run():
        async with simulation_match() as (conn, match_id), scoring_fans(conn, 3) as fans:
            for user_id, bucket in zip(fans, BUCKETS):
                await create_prediction(conn, match_id, user_id, PredictionRequest(innings=1, over=1, bucket=bucket))
            for _ in deliveries[:-1]:
                await simulator.generate_delivery(conn, match_id)
            assert all(row["points"] is None for row in await results(conn, match_id))
            await simulator.generate_delivery(conn, match_id)

            settled = await results(conn, match_id)
            assert [row["actual_bucket"] for row in settled] == [actual] * 3
            assert [row["points"] for row in settled] == points
            assert all(row["settled_at"] is not None for row in settled)

            async with asyncpg.create_pool(os.environ["TEST_DATABASE_URL"], min_size=2, max_size=2) as pool:
                async def retry():
                    async with pool.acquire() as retry_conn:
                        await settle_over(retry_conn, match_id, 1, 1, 1)

                await asyncio.gather(retry(), retry())

            migration = Path(__file__).resolve().parents[1] / "migrations" / "007_prediction_settlement.sql"
            await conn.execute(migration.read_text(encoding="utf-8"))
            assert await results(conn, match_id) == settled

    asyncio.run(run())


def test_innings_ending_over_scores_and_unplayed_over_is_void(monkeypatch):
    outcomes = iter(["wide", "wicket", "wicket"])
    monkeypatch.setattr(simulator.random, "choice", lambda _: next(outcomes))

    async def run():
        async with simulation_match() as (conn, match_id), scoring_fans(conn, 1) as (fan,):
            await create_prediction(conn, match_id, fan, PredictionRequest(innings=1, over=1, bucket="0-5"))
            await simulator.generate_delivery(conn, match_id)
            await create_prediction(conn, match_id, fan, PredictionRequest(innings=1, over=2, bucket="0-5"))
            await simulator.generate_delivery(conn, match_id)
            await simulator.generate_delivery(conn, match_id)
            settled = await results(conn, match_id)
            assert [(row["over_number"], row["actual_bucket"], row["points"]) for row in settled] == [
                (1, "0-5", 10), (2, None, 0)
            ]
            assert all(row["settled_at"] is not None for row in settled)

    asyncio.run(run())


def test_settlement_failure_rolls_back_closing_ball_and_points(monkeypatch):
    monkeypatch.setattr(simulator.random, "choice", lambda _: 1)

    async def run():
        async with simulation_match() as (conn, match_id), scoring_fans(conn, 1) as (fan,):
            await create_prediction(conn, match_id, fan, PredictionRequest(innings=1, over=1, bucket="6-10"))
            for _ in range(5):
                await simulator.generate_delivery(conn, match_id)

            async def fail_after_update(*args):
                await settle_over(*args)
                raise RuntimeError("simulated settlement failure")

            with monkeypatch.context() as patch:
                patch.setattr(simulator, "settle_over", fail_after_update)
                with pytest.raises(RuntimeError, match="simulated settlement failure"):
                    await simulator.generate_delivery(conn, match_id)

            assert await conn.fetchval("SELECT max(seq) FROM public.balls WHERE match_id=$1", match_id) == 5
            assert (await results(conn, match_id))[0]["points"] is None
            assert (await simulator.generate_delivery(conn, match_id))["seq"] == 6
            assert (await results(conn, match_id))[0]["points"] == 10

    asyncio.run(run())
