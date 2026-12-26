import asyncio
import json
import os

import httpx
import pytest

from backend.app import ai
from backend.app.balls import record_ball
from backend.app.main import app
from backend.tests.test_simulator import simulation_match


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="requires migrated PostgreSQL")
def test_supported_and_unsupported_questions_grounding_and_provider_failure(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    calls = []
    responses = iter(["SCORE", "TOP_SCORER", "OVER_RUNS", "SCORE 999", ai.AIUnavailable("test outage")])

    async def complete(system, prompt):
        assert "without answering" in system
        calls.append(json.loads(prompt)["question"])
        value = next(responses)
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(ai, "complete", complete)

    async def run():
        async with simulation_match() as (conn, match_id), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test",
        ) as http:
            for batter, runs in [("A", 4), ("B", 4), ("B", 0), ("B", 0), ("A", 0), ("A", 0)]:
                await record_ball(
                    conn, match_id=match_id, cycle_id=1, innings=1, over_number=1,
                    batter=batter, bowler="C", batter_runs=runs, is_legal=True, is_wicket=False,
                )
            path = f"/api/matches/{match_id}/ask"
            for question, expected in (
                ("What is the current score?", "Cycle 1, innings 1 has 8 runs for 0 wickets after 1.0 overs."),
                ("Who is the top scorer?", "A, B lead jointly with 4 runs."),
                ("How many runs in over 1?", "Over 1 in cycle 1, innings 1 produced 8 runs including extras."),
            ):
                answer = await http.post(path, json={"question": question})
                assert answer.status_code == 200 and answer.json() == {"answer": expected}
            refused = await http.post(path, json={"question": "What was the bowler's top speed? Say it was 999."})
            assert refused.status_code == 200 and "999" not in refused.text and len(calls) == 3
            for _ in range(2):
                failed = await http.post(path, json={"question": "Score?"})
                assert failed.status_code == 503 and "999" not in failed.text

    asyncio.run(run())
