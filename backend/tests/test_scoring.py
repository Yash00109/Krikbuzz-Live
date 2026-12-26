import asyncio
import os
from contextlib import asynccontextmanager
from uuid import uuid4

import asyncpg
import pytest

from backend.app.balls import record_ball
from backend.app.scoring import InningsScore, calculate_innings_score


pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"), reason="requires migrated local PostgreSQL"
)


@asynccontextmanager
async def scoring_database():
    async with asyncpg.create_pool(os.environ["TEST_DATABASE_URL"], min_size=1, max_size=1) as pool:
        async with pool.acquire() as conn:
            transaction = conn.transaction()
            await transaction.start()
            try:
                match_id, other_match_id = (f"score-test-{uuid4().hex}" for _ in range(2))
                await conn.execute(
                    "INSERT INTO public.matches (id, name) VALUES ($1, 'Score Test'), ($2, 'Score Test')",
                    match_id,
                    other_match_id,
                )
                yield conn, match_id, other_match_id
            finally:
                await transaction.rollback()


async def deliver(conn, match_id, **changes):
    delivery = {
        "cycle_id": 1,
        "innings": 1,
        "over_number": 1,
        "batter": "Batter A",
        "bowler": "Bowler B",
        "batter_runs": 0,
        "is_legal": True,
        "is_wicket": False,
    }
    return await record_ball(conn, match_id=match_id, **(delivery | changes))


def test_empty_innings_and_runs_before_any_legal_ball():
    async def run():
        async with scoring_database() as (conn, match_id, _):
            scope = {"match_id": match_id, "cycle_id": 1, "innings": 1}
            assert await calculate_innings_score(conn, **scope) == InningsScore(0, 0, 0, "0.0", 0.0, {})

            await deliver(conn, match_id, extra_runs=2, extra_type="wide", is_legal=False)
            await deliver(
                conn, match_id, batter_runs=4, extra_runs=1, extra_type="no_ball", is_legal=False
            )
            assert await calculate_innings_score(conn, **scope) == InningsScore(
                7, 0, 0, "0.0", 0.0, {"Batter A": 4}
            )

    asyncio.run(run())


def test_runs_wickets_and_batter_totals_with_extras():
    async def run():
        async with scoring_database() as (conn, match_id, _):
            await deliver(conn, match_id, batter_runs=4)
            await deliver(conn, match_id, batter_runs=1)
            await deliver(conn, match_id, batter="Batter C", batter_runs=2)
            await deliver(conn, match_id, batter="Batter C", is_wicket=True)
            scope = {"match_id": match_id, "cycle_id": 1, "innings": 1}
            assert await calculate_innings_score(conn, **scope) == InningsScore(
                7, 1, 4, "0.4", 10.5, {"Batter A": 5, "Batter C": 2}
            )

            await deliver(conn, match_id, extra_runs=2, extra_type="wide", is_legal=False)
            await deliver(
                conn, match_id, batter="Batter C", batter_runs=3, extra_runs=1,
                extra_type="no_ball", is_legal=False,
            )
            assert await calculate_innings_score(conn, **scope) == InningsScore(
                13, 1, 4, "0.4", 19.5, {"Batter A": 5, "Batter C": 5}
            )

            await deliver(conn, match_id, extra_runs=2, extra_type="bye")
            assert await calculate_innings_score(conn, **scope) == InningsScore(
                15, 1, 5, "0.5", 18.0, {"Batter A": 5, "Batter C": 5}
            )

    asyncio.run(run())


def test_overs_at_six_and_forty_seven_legal_balls():
    async def run():
        async with scoring_database() as (conn, match_id, _):
            scope = {"match_id": match_id, "cycle_id": 1, "innings": 1}
            for _ in range(5):
                await deliver(conn, match_id, batter_runs=1)
            assert (await calculate_innings_score(conn, **scope)).overs == "0.5"

            await deliver(conn, match_id, batter_runs=1)
            assert (await calculate_innings_score(conn, **scope)).overs == "1.0"

            for ball_index in range(6, 47):
                await deliver(conn, match_id, batter_runs=1, over_number=ball_index // 6 + 1)
            assert await calculate_innings_score(conn, **scope) == InningsScore(
                47, 0, 47, "7.5", 6.0, {"Batter A": 47}
            )

    asyncio.run(run())


def test_score_is_scoped_to_match_cycle_and_innings():
    async def run():
        async with scoring_database() as (conn, match_id, other_match_id):
            await deliver(conn, match_id, batter_runs=1)
            await deliver(conn, match_id, innings=2, batter_runs=2)
            await deliver(conn, match_id, cycle_id=2, batter_runs=3)
            await deliver(conn, other_match_id, batter_runs=4)

            for expected, scope in (
                (1, (match_id, 1, 1)),
                (2, (match_id, 1, 2)),
                (3, (match_id, 2, 1)),
                (4, (other_match_id, 1, 1)),
            ):
                scoped_match_id, cycle_id, innings = scope
                assert await calculate_innings_score(
                    conn, match_id=scoped_match_id, cycle_id=cycle_id, innings=innings
                ) == InningsScore(expected, 0, 1, "0.1", expected * 6, {"Batter A": expected})

    asyncio.run(run())
