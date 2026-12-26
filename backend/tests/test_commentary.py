import asyncio
import json
import os

import asyncpg
import pytest
from websockets.asyncio.client import connect

from backend.app import ai, simulator
from backend.app.commentary import BALL_FACTS, process_commentary
from backend.tests.test_live import loopback_server, receive_ball
from backend.tests.test_simulator import simulation_match


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="requires migrated PostgreSQL")
def test_commentary_retries_without_blocking_balls_and_publishes_once(monkeypatch):
    url = os.environ["TEST_DATABASE_URL"]
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setattr(simulator.random, "choice", lambda _: 4)

    async def run():
        entered, release = asyncio.Event(), asyncio.Event()
        inputs = []

        async def provider(system, prompt):
            assert "only the supplied delivery fields" in system
            facts = json.loads(prompt)
            assert set(facts) == set(BALL_FACTS)
            assert facts["batter_runs"] == 4
            inputs.append(facts)
            if len(inputs) == 1:
                entered.set()
                await release.wait()
                raise ai.AIUnavailable("mock outage")
            return "Home Batter 1 scores four runs."

        monkeypatch.setattr(ai, "complete", provider)
        async with simulation_match() as (conn, match_id), loopback_server() as port:
            worker = await asyncpg.connect(url)
            try:
                ws = f"ws://127.0.0.1:{port}/ws?matchId={match_id}"
                async with connect(ws + "&since=0") as peer:
                    await simulator.generate_delivery(conn, match_id)
                    stalled = asyncio.create_task(process_commentary(worker))
                    try:
                        await asyncio.wait_for(entered.wait(), 3)
                        assert not await process_commentary(conn)
                        assert (await receive_ball(peer))["seq"] == 1
                        await asyncio.wait_for(simulator.generate_delivery(conn, match_id), 1)
                        assert (await receive_ball(peer))["seq"] == 2
                    finally:
                        release.set()
                        await stalled
                    assert await conn.fetchval(
                        "SELECT attempts FROM public.ball_commentary WHERE match_id=$1 AND seq=1", match_id
                    ) == 1
                    assert await conn.fetchval(
                        "SELECT text FROM public.ball_commentary WHERE match_id=$1 AND seq=1", match_id
                    ) is None
                    await conn.execute(
                        "UPDATE public.ball_commentary SET next_attempt_at=now()-interval '1 minute' WHERE match_id=$1 AND seq=1",
                        match_id,
                    )
                    assert await process_commentary(conn)
                    update = await receive_ball(peer)
                    assert (update["type"], update["seq"], update["text"]) == (
                        "commentary", 1, "Home Batter 1 scores four runs.",
                    )
                    assert await conn.fetchval(
                        "SELECT count(*) FROM public.match_events WHERE match_id=$1 AND kind='commentary'", match_id
                    ) == 1
                async with connect(ws + "&since=0") as replay:
                    assert (await receive_ball(replay))["commentary"] == update["text"]
                async with connect(ws + "&since=2&afterEvent=0") as reconnect:
                    assert await receive_ball(reconnect) == update
            finally:
                await worker.close()

    asyncio.run(run())
