import asyncpg


async def settle_over(
    conn: asyncpg.Connection, match_id: str, cycle_id: int, innings: int, over_number: int
) -> bool:
    """Set scores once for an over that the simulator has just closed."""
    result = await conn.execute(
        """
        WITH totals AS (
            SELECT sum(batter_runs::bigint + extra_runs) AS runs
            FROM public.balls
            WHERE match_id=$1 AND cycle_id=$2 AND innings=$3 AND over_number=$4
        ), result AS (
            SELECT CASE WHEN runs <= 5 THEN '0-5'
                        WHEN runs <= 10 THEN '6-10'
                        ELSE '11+' END AS bucket
            FROM totals WHERE runs IS NOT NULL
        )
        UPDATE public.predictions AS p
        SET actual_bucket = result.bucket,
            points = CASE WHEN p.bucket = result.bucket THEN 10
                          WHEN abs(array_position(ARRAY['0-5', '6-10', '11+'], p.bucket)
                                 - array_position(ARRAY['0-5', '6-10', '11+'], result.bucket)) = 1 THEN 3
                          ELSE 0 END,
            settled_at = clock_timestamp()
        FROM result
        WHERE p.match_id=$1 AND p.cycle_id=$2 AND p.innings=$3 AND p.over_number=$4
          AND p.settled_at IS NULL
        """,
        match_id, cycle_id, innings, over_number,
    )
    return result != "UPDATE 0"


async def void_unplayed_overs(
    conn: asyncpg.Connection, match_id: str, cycle_id: int, innings: int, last_over: int
) -> bool:
    result = await conn.execute(
        """
        UPDATE public.predictions
        SET points=0, settled_at=clock_timestamp()
        WHERE match_id=$1 AND cycle_id=$2 AND innings=$3 AND over_number>$4 AND settled_at IS NULL
        """,
        match_id, cycle_id, innings, last_over,
    )
    return result != "UPDATE 0"
