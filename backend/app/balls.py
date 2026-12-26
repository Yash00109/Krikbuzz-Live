from datetime import datetime

import asyncpg


async def record_ball(
    conn: asyncpg.Connection,
    *,
    match_id: str,
    cycle_id: int,
    innings: int,
    over_number: int,
    batter: str,
    bowler: str,
    batter_runs: int,
    is_legal: bool,
    is_wicket: bool,
    extra_runs: int = 0,
    extra_type: str | None = None,
    timestamp: datetime | None = None,
) -> asyncpg.Record:
    """Store a delivery and return its row, including the match-wide sequence."""
    # Prediction submission takes the same match lock before checking eligibility.
    # Keeping allocation and insertion in one statement rolls back the counter on failure.
    return await conn.fetchrow(
        """
        WITH locked_match AS (
            SELECT id FROM public.matches WHERE id=$1 FOR NO KEY UPDATE
        ), allocation AS (
            INSERT INTO public.match_ball_sequences (match_id, last_seq)
            VALUES (coalesce((SELECT id FROM locked_match), $1), 1)
            ON CONFLICT (match_id) DO UPDATE
            SET last_seq = match_ball_sequences.last_seq + 1
            RETURNING match_id, last_seq
        ), inserted AS (
        INSERT INTO public.balls (
            match_id, seq, cycle_id, innings, over_number, batter, bowler,
            batter_runs, extra_runs, extra_type, is_legal, is_wicket, "timestamp"
        )
        SELECT match_id, last_seq, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11,
               COALESCE($12::timestamptz, clock_timestamp())
        FROM allocation
        RETURNING match_id, seq, cycle_id, innings, over_number, batter, bowler,
                  batter_runs, extra_runs, extra_type, is_legal, is_wicket, "timestamp"
        ), queued AS (
            INSERT INTO public.ball_commentary(match_id, seq) SELECT match_id, seq FROM inserted
        )
        SELECT * FROM inserted
        """,
        match_id,
        cycle_id,
        innings,
        over_number,
        batter,
        bowler,
        batter_runs,
        extra_runs,
        extra_type,
        is_legal,
        is_wicket,
        timestamp,
    )
