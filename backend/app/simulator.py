import asyncio
import logging
import random
from contextlib import aclosing, asynccontextmanager
from dataclasses import dataclass

import asyncpg
from fastapi import HTTPException

from .balls import record_ball
from .ai import ai_setting
from .commentary import commentary_worker
from .events import publish_event
from .leaderboard import leaderboard
from .settlement import settle_over, void_unplayed_overs
from .signup import database


DELIVERY_INTERVAL = 2.5
OVERS_PER_INNINGS = 2
WICKETS_PER_INNINGS = 2
BALLS_PER_OVER = 6
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MatchPosition:
    cycle_id: int = 1
    innings: int = 1
    legal_balls: int = 0
    wickets: int = 0

    @property
    def over_number(self) -> int:
        return self.legal_balls // BALLS_PER_OVER + 1


def innings_complete(legal_balls: int, wickets: int) -> bool:
    return legal_balls >= OVERS_PER_INNINGS * BALLS_PER_OVER or wickets >= WICKETS_PER_INNINGS


async def lock_match(conn: asyncpg.Connection, match_id: str):
    if not await conn.fetchval("SELECT id FROM public.matches WHERE id=$1 FOR NO KEY UPDATE", match_id):
        raise HTTPException(404, "Match not found")


async def next_delivery_position(conn: asyncpg.Connection, match_id: str) -> MatchPosition:
    latest = await conn.fetchrow(
        "SELECT cycle_id, innings FROM public.balls WHERE match_id=$1 ORDER BY seq DESC LIMIT 1",
        match_id,
    )
    if latest is None:
        return MatchPosition()

    cycle_id, innings = latest["cycle_id"], latest["innings"]
    progress = await conn.fetchrow(
        """
        SELECT count(*) FILTER (WHERE is_legal) AS legal_balls,
               count(*) FILTER (WHERE is_wicket) AS wickets
        FROM public.balls
        WHERE match_id=$1 AND cycle_id=$2 AND innings=$3
        """,
        match_id, cycle_id, innings,
    )
    legal_balls, wickets = progress["legal_balls"], progress["wickets"]
    if innings_complete(legal_balls, wickets):
        if innings >= 2:
            return MatchPosition(cycle_id + 1)
        return MatchPosition(cycle_id, innings + 1)
    return MatchPosition(cycle_id, innings, legal_balls, wickets)


async def generate_delivery(conn: asyncpg.Connection, match_id: str) -> asyncpg.Record:
    async with conn.transaction():
        await lock_match(conn, match_id)
        position = await next_delivery_position(conn, match_id)
        outcome = random.choice((0, 1, 1, 2, 4, 6, "wide", "wicket"))
        batting_side = "Home" if position.innings == 1 else "Away"
        bowling_side = "Away" if position.innings == 1 else "Home"
        ball = await record_ball(
            conn, match_id=match_id, cycle_id=position.cycle_id,
            innings=position.innings, over_number=position.over_number,
            batter=f"{batting_side} Batter {position.wickets + 1}", bowler=f"{bowling_side} Bowler",
            batter_runs=outcome if isinstance(outcome, int) else 0,
            extra_runs=1 if outcome == "wide" else 0,
            extra_type="wide" if outcome == "wide" else None,
            is_legal=outcome != "wide", is_wicket=outcome == "wicket",
        )
        legal_balls = position.legal_balls + int(ball["is_legal"])
        wickets = position.wickets + int(ball["is_wicket"])
        ended = innings_complete(legal_balls, wickets)
        changed = False
        if ended or (ball["is_legal"] and legal_balls % BALLS_PER_OVER == 0):
            changed = await settle_over(conn, match_id, position.cycle_id, position.innings, position.over_number)
        if ended:
            voided = await void_unplayed_overs(conn, match_id, position.cycle_id, position.innings, position.over_number)
            changed = changed or voided
        if changed:
            board = await leaderboard(conn, match_id, position.cycle_id)
            await publish_event(conn, match_id, "leaderboard", board, after_seq=ball["seq"])
        return ball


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
    tasks = [asyncio.create_task(run_simulator())]
    if ai_setting("AI_COMMENTARY_ENABLED") == "1":
        tasks.append(asyncio.create_task(commentary_worker()))
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
