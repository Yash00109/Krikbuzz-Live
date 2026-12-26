from datetime import datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, BeforeValidator

from .auth import UserModel, get_current_admin, get_current_fan, get_current_user
from .simulator import generate_delivery, simulator_lifespan
from .signup import database, router

app = FastAPI(lifespan=simulator_lifespan)
app.include_router(router)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Validation inputs can contain passwords, including inside rejected fields.
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": error["loc"], "type": error["type"]} for error in exc.errors()
    ]})


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


# --- bearer-auth dependencies ---

@app.get("/api/auth/me")
async def me(current: UserModel = Depends(get_current_user)) -> UserModel:
    """Return the authenticated user's public fields."""
    return current


class MatchSummary(BaseModel):
    id: str
    name: str


class MatchList(BaseModel):
    matches: list[MatchSummary]


@app.get("/api/matches")
async def list_matches(conn=Depends(database)) -> MatchList:
    rows = await conn.fetch("SELECT id, name FROM public.matches ORDER BY id")
    return MatchList(matches=[MatchSummary(id=row["id"], name=row["name"]) for row in rows])


class BallRecord(BaseModel):
    match_id: str
    seq: int
    cycle_id: int
    innings: int
    over_number: int
    batter: str
    bowler: str
    batter_runs: int
    extra_runs: int
    extra_type: str | None
    is_legal: bool
    is_wicket: bool
    timestamp: datetime


class BallHistory(BaseModel):
    balls: list[BallRecord]


def parse_ball_cursor(value: str | int) -> int:
    if isinstance(value, int):
        return value
    if not (value.isascii() and value.isdecimal()):
        raise ValueError("since must contain only decimal digits")
    return int(value)


@app.get("/api/matches/{match_id}/balls")
async def list_balls(
    match_id: str,
    since: Annotated[int, Query(ge=0, le=2**63 - 1), BeforeValidator(parse_ball_cursor)] = 0,
    conn=Depends(database),
) -> BallHistory:
    # The left join distinguishes an empty history from a missing match in one query.
    rows = await conn.fetch(
        """
        SELECT b.match_id, b.seq, b.cycle_id, b.innings, b.over_number, b.batter,
               b.bowler, b.batter_runs, b.extra_runs, b.extra_type, b.is_legal,
               b.is_wicket, b."timestamp"
        FROM public.matches AS m
        LEFT JOIN public.balls AS b ON b.match_id = m.id AND b.seq > $2
        WHERE m.id = $1
        ORDER BY b.seq
        """,
        match_id,
        since,
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Match not found")
    return BallHistory(balls=[BallRecord(**dict(row)) for row in rows if row["seq"] is not None])


# --- protected match routes ---

@app.post("/api/matches/{match_id}/simulate")
async def simulate_admin(
    match_id: str,
    _admin: UserModel = Depends(get_current_admin),
    conn=Depends(database),
) -> BallRecord:
    """Persist one delivery through the same generator used by the automatic demo."""
    return BallRecord(**dict(await generate_delivery(conn, match_id)))


@app.post("/api/matches/{match_id}/predictions")
async def submit_prediction(
    current: UserModel = Depends(get_current_fan),
) -> dict:
    """Fan-only: submit a prediction bucket for the next over."""
    return {"status": "prediction accepted", "fan": current.id}
