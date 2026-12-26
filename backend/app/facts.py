from dataclasses import asdict

import asyncpg
from fastapi import HTTPException

from .scoring import calculate_innings_score
from .simulator import BALLS_PER_OVER, innings_complete


async def get_match_facts(
    conn: asyncpg.Connection, match_id: str, cycle_id: int | None = None, innings: int | None = None
) -> dict:
    async with conn.transaction(isolation="repeatable_read", readonly=True):
        match = await conn.fetchrow("SELECT name FROM public.matches WHERE id=$1", match_id)
        if match is None:
            raise HTTPException(404, "Match not found")
        latest_seq = await conn.fetchval(
            "SELECT coalesce(max(seq), 0) FROM public.balls WHERE match_id=$1", match_id,
        )
        scope = await conn.fetchrow(
            """
            SELECT cycle_id, innings FROM public.balls WHERE match_id=$1
            AND ($2::bigint IS NULL OR cycle_id=$2) AND ($3::integer IS NULL OR innings=$3)
            AND ($2::bigint IS NOT NULL OR cycle_id=coalesce(
                (SELECT cycle_id FROM public.balls WHERE match_id=$1 ORDER BY seq DESC LIMIT 1), 1))
            ORDER BY seq DESC LIMIT 1
            """,
            match_id, cycle_id, innings,
        )
        if scope is None and (latest_seq or cycle_id not in (None, 1) or innings not in (None, 1)):
            raise HTTPException(404, "No deliveries are stored for that cycle and innings")
        cycle, inning = tuple(scope) if scope else (1, 1)
        score = await calculate_innings_score(conn, match_id=match_id, cycle_id=cycle, innings=inning)
        overs = await conn.fetch(
            """
            SELECT over_number AS over, sum(batter_runs::bigint + extra_runs) AS runs,
                   count(*) FILTER (WHERE is_legal) AS legal_balls
            FROM public.balls WHERE match_id=$1 AND cycle_id=$2 AND innings=$3
            GROUP BY over_number ORDER BY over_number
            """,
            match_id, cycle, inning,
        )
        closed = innings_complete(score.legal_balls, score.wickets)
        top_runs = max(score.batter_totals.values(), default=0)
        return {
            "match_id": match_id, "name": match["name"], "cycle_id": cycle, "innings": inning,
            "last_seq": latest_seq, "score": asdict(score),
            "top_scorers": [
                {"batter": batter, "runs": runs} for batter, runs in sorted(score.batter_totals.items())
                if runs == top_runs
            ],
            "completed_overs": [
                {"over": row["over"], "runs": int(row["runs"]), "legal_balls": row["legal_balls"]}
                for row in overs
                if row["legal_balls"] >= BALLS_PER_OVER or (closed and row["over"] == overs[-1]["over"])
            ],
        }
