from dataclasses import dataclass

import asyncpg


@dataclass(frozen=True)
class InningsScore:
    total_runs: int
    wickets: int
    legal_balls: int
    overs: str
    run_rate: float
    batter_totals: dict[str, int]


async def calculate_innings_score(
    conn: asyncpg.Connection, *, match_id: str, cycle_id: int, innings: int
) -> InningsScore:
    """Calculate one innings from its recorded deliveries."""
    rows = await conn.fetch(
        """
        SELECT batter,
               sum(batter_runs) AS batter_runs,
               sum(extra_runs) AS extra_runs,
               count(*) FILTER (WHERE is_wicket) AS wickets,
               count(*) FILTER (WHERE is_legal) AS legal_balls
        FROM public.balls
        WHERE match_id = $1 AND cycle_id = $2 AND innings = $3
        GROUP BY batter
        """,
        match_id,
        cycle_id,
        innings,
    )
    batter_totals = {row["batter"]: row["batter_runs"] for row in rows}
    total_runs = sum(batter_totals.values()) + sum(row["extra_runs"] for row in rows)
    legal_balls = sum(row["legal_balls"] for row in rows)
    completed_overs, balls_in_over = divmod(legal_balls, 6)

    return InningsScore(
        total_runs=total_runs,
        wickets=sum(row["wickets"] for row in rows),
        legal_balls=legal_balls,
        overs=f"{completed_overs}.{balls_in_over}",
        run_rate=total_runs * 6 / legal_balls if legal_balls else 0.0,
        batter_totals=batter_totals,
    )
