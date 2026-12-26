import asyncpg
from fastapi import HTTPException


async def leaderboard(conn: asyncpg.Connection, match_id: str, cycle_id: int | None = None) -> dict:
    current = await conn.fetchval(
        """
        SELECT coalesce((SELECT cycle_id FROM public.balls WHERE match_id=$1 ORDER BY seq DESC LIMIT 1), 1)
        FROM public.matches WHERE id=$1
        """,
        match_id,
    )
    if current is None:
        raise HTTPException(404, "Match not found")
    cycle = current if cycle_id is None else cycle_id
    rows = await conn.fetch(
        """
        WITH totals AS (
            SELECT user_id, sum(points) AS points
            FROM public.predictions
            WHERE match_id=$1 AND cycle_id=$2 AND settled_at IS NOT NULL
            GROUP BY user_id
        )
        SELECT u.id AS user_id, u.name, totals.points,
               rank() OVER (ORDER BY totals.points DESC) AS rank
        FROM totals JOIN public.users u ON u.id=totals.user_id
        ORDER BY totals.points DESC, u.id
        """,
        match_id, cycle,
    )
    return {"match_id": match_id, "cycle_id": cycle, "entries": [dict(row) for row in rows]}
