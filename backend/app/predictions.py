from typing import Annotated, Literal

import asyncpg
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .simulator import OVERS_PER_INNINGS, lock_match, next_delivery_position


RunBucket = Literal["0-5", "6-10", "11+"]
PositiveInteger = Annotated[int, Field(strict=True, ge=1)]


class PredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    innings: PositiveInteger
    over: PositiveInteger
    bucket: RunBucket


class PredictionReceipt(PredictionRequest):
    id: int
    match_id: str
    cycle_id: int


async def create_prediction(
    conn: asyncpg.Connection, match_id: str, user_id: int, prediction: PredictionRequest
) -> PredictionReceipt:
    async with conn.transaction():
        await lock_match(conn, match_id)
        return await insert_eligible_prediction(conn, match_id, user_id, prediction)


async def insert_eligible_prediction(
    conn: asyncpg.Connection, match_id: str, user_id: int, prediction: PredictionRequest
) -> PredictionReceipt:
    position = await next_delivery_position(conn, match_id)
    started = await conn.fetchval(
        """
        SELECT EXISTS (
            SELECT 1 FROM public.balls
            WHERE match_id=$1 AND cycle_id=$2 AND innings=$3 AND over_number=$4
        )
        """,
        match_id, position.cycle_id, position.innings, position.over_number,
    )
    eligible_over = position.over_number + int(started)
    if (
        prediction.innings != position.innings
        or prediction.over != eligible_over
        or eligible_over > OVERS_PER_INNINGS
    ):
        raise HTTPException(409, "Only the next unstarted over in the current innings is eligible")

    row = await conn.fetchrow(
        """
        INSERT INTO public.predictions (match_id, user_id, cycle_id, innings, over_number, bucket)
        VALUES ($1, $2, $3, $4, $5, $6)
        ON CONFLICT (match_id, cycle_id, innings, over_number, user_id) DO NOTHING
        RETURNING id, match_id, cycle_id, innings, over_number AS "over", bucket
        """,
        match_id, user_id, position.cycle_id, prediction.innings, prediction.over, prediction.bucket,
    )
    if row is None:
        raise HTTPException(409, "Prediction already exists for this over")
    return PredictionReceipt(**dict(row))
