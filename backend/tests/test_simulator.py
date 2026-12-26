import asyncio
import os
from contextlib import asynccontextmanager
from uuid import uuid4

import asyncpg
import pytest

from backend.app import simulator
from backend.app.main import app


pytestmark = pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="requires migrated PostgreSQL")


@asynccontextmanager
async def simulation_match():
    conn = await asyncpg.connect(os.environ["TEST_DATABASE_URL"])
    match_id = f"sim-test-{uuid4().hex}"
    try:
        await conn.execute("INSERT INTO public.matches (id, name) VALUES ($1, 'Test Match')", match_id)
        yield conn, match_id
    finally:
        await conn.execute("DELETE FROM public.balls WHERE match_id=$1", match_id)
        await conn.execute("DELETE FROM public.match_ball_sequences WHERE match_id=$1", match_id)
        await conn.execute("DELETE FROM public.matches WHERE id=$1", match_id)
        await conn.close()


async def recent_deliveries(conn, match_id, count):
    async with asyncio.timeout(12):
        while True:
            rows = await conn.fetch(
                'SELECT seq, "timestamp" FROM public.balls WHERE match_id=$1 ORDER BY seq', match_id
            )
            if len(rows) >= count:
                return rows
            await asyncio.sleep(0.05)


def test_automatic_cadence_single_owner_and_restart(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    original = simulator.run_simulator

    async def run():
        async with simulation_match() as (conn, match_id):
            monkeypatch.setattr(simulator, "run_simulator", lambda: original(match_id))
            async with app.router.lifespan_context(app):
                await recent_deliveries(conn, match_id, 1)
                rival = asyncio.create_task(original(match_id))
                try:
                    rows = await recent_deliveries(conn, match_id, 3)
                    assert [row["seq"] for row in rows] == [1, 2, 3]
                    gaps = [(b["timestamp"] - a["timestamp"]).total_seconds() for a, b in zip(rows, rows[1:])]
                    print(f"Local automatic generation gaps (s): {gaps}")
                    assert all(2.25 <= gap < 3.0 for gap in gaps)
                finally:
                    rival.cancel()
                    await asyncio.gather(rival, return_exceptions=True)

            async with app.router.lifespan_context(app):
                restarted = await recent_deliveries(conn, match_id, 4)
            assert restarted[:3] == rows
            assert restarted[3]["seq"] == 4

    asyncio.run(run())
