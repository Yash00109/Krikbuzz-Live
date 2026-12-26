import asyncio
import json
import os

import httpx
import pytest
from websockets.asyncio.client import connect

from backend.app import simulator
from backend.app.balls import record_ball
from backend.app.predictions import PredictionRequest, create_prediction
from backend.app.settlement import settle_over
from backend.tests.test_live import loopback_server, receive_ball
from backend.tests.test_settlement import scoring_fans
from backend.tests.test_simulator import simulation_match


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="requires migrated PostgreSQL")
def test_leaderboard_scope_ties_and_live_updates(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    monkeypatch.setattr(simulator.random, "choice", lambda _: 1)

    async def run():
        async with simulation_match() as (conn, match_id), scoring_fans(conn, 3) as fans:
            async with loopback_server() as port, httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
                path = f"/api/matches/{match_id}/leaderboard"
                assert (await client.get(path)).json() == {"match_id": match_id, "cycle_id": 1, "entries": []}
                assert (await client.get("/api/matches/missing/leaderboard")).status_code == 404
                async with connect(f"ws://127.0.0.1:{port}/ws?matchId={match_id}") as peer:
                    for fan, bucket in zip(fans, ("0-5", "11+", "6-10")):
                        await create_prediction(conn, match_id, fan, PredictionRequest(innings=1, over=1, bucket=bucket))
                    await simulator.generate_delivery(conn, match_id)
                    for fan in fans:
                        await create_prediction(conn, match_id, fan, PredictionRequest(innings=1, over=2, bucket="6-10"))
                    for over in (1, 2):
                        for _ in range(5 if over == 1 else 6):
                            await simulator.generate_delivery(conn, match_id)
                        for _ in range(6):
                            assert (await receive_ball(peer))["type"] == "ball"
                        event = json.loads(await asyncio.wait_for(peer.recv(), 3))
                        assert event.pop("type") == "leaderboard"
                        event.pop("event_id")
                        assert event == (await client.get(path)).json()
                    assert [(e["user_id"], e["points"], e["rank"]) for e in event["entries"]] == [
                        (fans[2], 20, 1), (fans[0], 13, 2), (fans[1], 13, 2),
                    ]
                    await settle_over(conn, match_id, 1, 1, 2)
                    assert (await client.get(path)).json() == event
                    with pytest.raises(TimeoutError):
                        await asyncio.wait_for(peer.recv(), 0.3)
                await record_ball(
                    conn, match_id=match_id, cycle_id=2, innings=1, over_number=1,
                    batter="A", bowler="B", batter_runs=0, is_legal=True, is_wicket=False,
                )
                assert (await client.get(path)).json()["entries"] == []
                assert (await client.get(path, params={"cycle_id": 1})).json() == event

    asyncio.run(run())
