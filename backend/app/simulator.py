import asyncio
import logging
import random
from contextlib import aclosing, asynccontextmanager, suppress

import asyncpg
from fastapi import HTTPException

from .balls import record_ball
from .signup import database


DELIVERY_INTERVAL = 2.5
logger = logging.getLogger(__name__)


async def generate_delivery(conn: asyncpg.Connection, match_id: str) -> asyncpg.Record:
    outcome = random.choice((0, 1, 1, 2, 4, 6, "wide", "wicket"))
    return await record_ball(
        conn, match_id=match_id, cycle_id=1, innings=1, over_number=1,
        batter="Demo Batter", bowler="Demo Bowler",
        batter_runs=outcome if isinstance(outcome, int) else 0,
        extra_runs=1 if outcome == "wide" else 0,
        extra_type="wide" if outcome == "wide" else None,
        is_legal=outcome != "wide", is_wicket=outcome == "wicket",
    )


async def run_simulator(match_id: str = "demo", interval: float = DELIVERY_INTERVAL):
    lock_key = f"krikbuzz:simulator:{match_id}"
    while True:
        try:
            async with aclosing(database()) as connections:
                conn = await anext(connections)
                if await conn.fetchval("SELECT pg_try_advisory_lock(hashtextextended($1, 0))", lock_key):
                    while True:
                        await generate_delivery(conn, match_id)
                        await asyncio.sleep(interval)
        except (OSError, TimeoutError, asyncpg.PostgresError, asyncpg.InterfaceError, HTTPException) as exc:
            logger.warning("Simulator paused for %s (%s)", match_id, type(exc).__name__)
        await asyncio.sleep(interval)


@asynccontextmanager
async def simulator_lifespan(app):
    task = asyncio.create_task(run_simulator())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
