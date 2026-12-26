import asyncio
import os

import httpx
import pytest

from backend.app.balls import record_ball
from backend.app.main import app
from backend.tests.test_simulator import simulation_match


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="requires migrated PostgreSQL")
def test_match_facts_ties_overs_and_separate_scopes(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])

    async def run():
        async with simulation_match() as (conn, match_id), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test",
        ) as client:
            route = f"/api/matches/{match_id}/facts"
            assert (await client.get(route)).json()["score"]["overs"] == "0.0"
            assert (await client.get(route, params={"cycle_id": 2})).status_code == 404

            async def deliver(batter, runs, *, cycle=1, innings=1, over=1, wide=False, wicket=False):
                await record_ball(
                    conn, match_id=match_id, cycle_id=cycle, innings=innings, over_number=over,
                    batter=batter, bowler="C", batter_runs=runs, extra_runs=2 if wide else 0,
                    extra_type="wide" if wide else None, is_legal=not wide, is_wicket=wicket,
                )

            for batter, runs in (("A", 4), ("A", 1), ("B", 3), ("B", 2), ("B", 0), ("A", 0)):
                if (batter, runs) == ("B", 0):
                    await deliver("B", 0, wide=True)
                await deliver(batter, runs)
            await deliver("C", 1, over=2, wicket=True)
            await deliver("D", 0, innings=2, wicket=True)
            await deliver("D", 0, innings=2, wicket=True)
            await deliver("Z", 6, cycle=2)

            current = (await client.get(route)).json()
            assert (current["cycle_id"], current["innings"], current["last_seq"]) == (2, 1, 11)
            assert current["score"]["total_runs"] == 6
            assert current["completed_overs"] == []
            historical = (await client.get(route, params={"cycle_id": 1, "innings": 1})).json()
            assert historical["score"] == {
                "total_runs": 13, "wickets": 1, "legal_balls": 7, "overs": "1.1",
                "run_rate": 78 / 7, "batter_totals": {"A": 5, "B": 5, "C": 1},
            }
            assert historical["top_scorers"] == [{"batter": "A", "runs": 5}, {"batter": "B", "runs": 5}]
            assert historical["completed_overs"] == [{"over": 1, "runs": 12, "legal_balls": 6}]
            early = (await client.get(route, params={"cycle_id": 1})).json()
            assert early["innings"] == 2 and early["score"]["wickets"] == 2
            assert early["completed_overs"] == [{"over": 1, "runs": 0, "legal_balls": 2}]
            assert (await client.get(route, params={"cycle_id": 2, "innings": 2})).status_code == 404

    asyncio.run(run())
