import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

import asyncpg
import pytest

from backend.app.balls import record_ball


pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"), reason="requires migrated local PostgreSQL"
)

DELIVERY = {
    "cycle_id": 1,
    "innings": 1,
    "over_number": 1,
    "batter": "Batter A",
    "bowler": "Bowler B",
    "batter_runs": 2,
    "is_legal": True,
    "is_wicket": False,
}


@asynccontextmanager
async def temporary_match(url):
    match_id = f"ball-test-{uuid4().hex}"
    conn = await asyncpg.connect(url)
    try:
        await conn.execute(
            "INSERT INTO public.matches (id, name) VALUES ($1, 'Ball Test')", match_id
        )
        yield match_id, conn
    finally:
        async with conn.transaction():
            await conn.execute("DELETE FROM public.balls WHERE match_id = $1", match_id)
            await conn.execute("DELETE FROM public.match_ball_sequences WHERE match_id = $1", match_id)
            await conn.execute("DELETE FROM public.matches WHERE id = $1", match_id)
        await conn.close()


def test_ball_survives_database_reconnection():
    url = os.environ["TEST_DATABASE_URL"]

    async def run():
        async with temporary_match(url) as (match_id, _):
            fields = DELIVERY | {
                "over_number": 3,
                "extra_runs": 1,
                "extra_type": "no_ball",
                "is_legal": False,
                "timestamp": datetime(2026, 12, 26, 12, tzinfo=timezone.utc),
            }
            writer = await asyncpg.connect(url)
            try:
                row = await record_ball(writer, match_id=match_id, **fields)
                assert dict(row) == fields | {"match_id": match_id, "seq": 1}
            finally:
                await writer.close()

            reader = await asyncpg.connect(url)
            try:
                stored = await reader.fetchrow(
                    "SELECT * FROM public.balls WHERE match_id = $1 AND seq = 1", match_id
                )
                assert dict(stored) == dict(row)
                wicket = await record_ball(
                    reader, match_id=match_id,
                    **(DELIVERY | {"innings": 2, "batter_runs": 0, "is_wicket": True}),
                )
                assert wicket["seq"] == 2
                assert wicket["is_wicket"] is True
                assert wicket["timestamp"].tzinfo is not None
            finally:
                await reader.close()

    asyncio.run(run())


def test_concurrent_ball_sequences_are_unique_per_match_across_cycles():
    url = os.environ["TEST_DATABASE_URL"]

    async def run():
        async with temporary_match(url) as (match_id, conn), asyncpg.create_pool(
            url, min_size=8, max_size=8
        ) as pool:
            async def create_ball():
                async with pool.acquire() as writer:
                    return await record_ball(writer, match_id=match_id, **DELIVERY)

            deliveries = await asyncio.gather(*(create_ball() for _ in range(24)))
            assert sorted(row["seq"] for row in deliveries) == list(range(1, 25))

            for expected, cycle_id, innings in ((25, 1, 2), (26, 2, 1)):
                row = await record_ball(
                    conn, match_id=match_id, **(DELIVERY | {"cycle_id": cycle_id, "innings": innings})
                )
                assert row["seq"] == expected

            stored = await conn.fetch(
                "SELECT seq, cycle_id, innings FROM public.balls WHERE match_id = $1 ORDER BY seq",
                match_id,
            )
            assert [tuple(row.values()) for row in stored] == [
                (seq, 1, 1) for seq in range(1, 25)
            ] + [(25, 1, 2), (26, 2, 1)]

            async with temporary_match(url) as (other_match_id, other_conn):
                first = await record_ball(other_conn, match_id=other_match_id, **DELIVERY)
                assert first["seq"] == 1

    asyncio.run(run())


def test_invalid_ball_writes_do_not_consume_a_sequence():
    url = os.environ["TEST_DATABASE_URL"]

    async def run():
        async with temporary_match(url) as (match_id, conn):
            with pytest.raises(asyncpg.ForeignKeyViolationError):
                await record_ball(conn, match_id=f"missing-{uuid4().hex}", **DELIVERY)

            first = await record_ball(conn, match_id=match_id, **DELIVERY)
            assert first["seq"] == 1
            with pytest.raises(asyncpg.CheckViolationError):
                await record_ball(conn, match_id=match_id, **DELIVERY, extra_runs=1)

            with pytest.raises(asyncpg.UniqueViolationError):
                await conn.execute(
                    "INSERT INTO public.balls SELECT * FROM public.balls WHERE match_id = $1 AND seq = 1",
                    match_id,
                )

            second = await record_ball(conn, match_id=match_id, **DELIVERY)
            assert second["seq"] == 2
            assert await conn.fetchval(
                "SELECT count(*) FROM public.balls WHERE match_id = $1", match_id
            ) == 2

    asyncio.run(run())
