import asyncio
import json
import os
from contextlib import aclosing
from datetime import datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, BeforeValidator

from .ask import MatchQuestion, answer_question
from .auth import UserModel, get_current_admin, get_current_fan, get_current_user
from .chat import ChatMessage, ChatRequest, post_message
from .events import events_after
from .facts import get_match_facts
from .leaderboard import leaderboard
from .predictions import PredictionReceipt, PredictionRequest, create_prediction
from .simulator import generate_delivery, simulator_lifespan
from .signup import database, router

app = FastAPI(lifespan=simulator_lifespan)
app.include_router(router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip() for origin in os.getenv(
            "FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",") if origin.strip()
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
MAX_BALL_SEQ = 2**63 - 1
BALL_POLL_INTERVAL = 0.2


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


@app.get("/api/matches/{match_id}/leaderboard")
async def match_leaderboard(
    match_id: str, cycle_id: Annotated[int | None, Query(ge=1, le=MAX_BALL_SEQ)] = None,
    conn=Depends(database),
) -> dict:
    return await leaderboard(conn, match_id, cycle_id)


@app.get("/api/matches/{match_id}/facts")
async def match_facts(
    match_id: str,
    cycle_id: Annotated[int | None, Query(ge=1, le=MAX_BALL_SEQ)] = None,
    innings: Annotated[int | None, Query(ge=1, le=2**31 - 1)] = None,
    conn=Depends(database),
) -> dict:
    return await get_match_facts(conn, match_id, cycle_id, innings)


@app.post("/api/matches/{match_id}/ask")
async def ask_match(match_id: str, body: MatchQuestion, conn=Depends(database)) -> dict[str, str]:
    return {"answer": await answer_question(conn, match_id, body.question)}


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
    since: Annotated[int, Query(ge=0, le=MAX_BALL_SEQ), BeforeValidator(parse_ball_cursor)] = 0,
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


async def wait_for_disconnect(socket: WebSocket):
    while (await socket.receive())["type"] != "websocket.disconnect":
        pass


async def send_ball_stream(socket: WebSocket, conn, match_id: str, cursor: int, event_cursor: int):
    receiver = asyncio.create_task(wait_for_disconnect(socket))
    try:
        while not receiver.done():
            rows = await conn.fetch(
                """
                SELECT b.*, c.text AS commentary FROM public.balls b
                LEFT JOIN public.ball_commentary c USING (match_id, seq)
                WHERE b.match_id=$1 AND b.seq>$2 ORDER BY b.seq LIMIT 256
                """,
                match_id, cursor,
            )
            for row in rows:
                if receiver.done():
                    return
                ball = BallRecord(**dict(row))
                frame = {"type": "ball", **ball.model_dump(mode="json")}
                if row["commentary"] is not None:
                    frame["commentary"] = row["commentary"]
                async with asyncio.timeout(5):
                    await socket.send_json(frame)
                cursor = ball.seq
            delivered = False
            for event in await events_after(conn, match_id, event_cursor):
                if event["after_seq"] > cursor or receiver.done():
                    break
                async with asyncio.timeout(5):
                    await socket.send_json({
                        "type": event["kind"], "event_id": event["id"], **json.loads(event["payload"])
                    })
                event_cursor = event["id"]
                delivered = True
            if not rows and not delivered:
                await asyncio.wait((receiver,), timeout=BALL_POLL_INTERVAL)
    except WebSocketDisconnect:
        return
    except TimeoutError:
        await socket.close(code=1013)
    finally:
        receiver.cancel()
        await asyncio.gather(receiver, return_exceptions=True)


@app.websocket("/ws")
async def match_socket(socket: WebSocket):
    match_ids = socket.query_params.getlist("matchId")
    cursors = socket.query_params.getlist("since")
    event_cursors = socket.query_params.getlist("afterEvent")
    try:
        if len(match_ids) != 1 or not match_ids[0] or len(cursors) > 1 or len(event_cursors) > 1:
            raise ValueError
        since = parse_ball_cursor(cursors[0]) if cursors else None
        after_event = parse_ball_cursor(event_cursors[0]) if event_cursors else None
        if any(cursor is not None and cursor > MAX_BALL_SEQ for cursor in (since, after_event)):
            raise ValueError
    except ValueError:
        await socket.close(code=1008)
        return

    match_id = match_ids[0]
    async with aclosing(database()) as connections:
        conn = await anext(connections)
        position = await conn.fetchrow(
            """
            SELECT coalesce((SELECT max(seq) FROM public.balls WHERE match_id=$1), 0) AS latest,
                   coalesce((SELECT max(id) FROM public.match_events WHERE match_id=$1), 0) AS event_cursor
            FROM public.matches WHERE id=$1
            """,
            match_id,
        )
        if (
            position is None
            or (since is not None and since > position["latest"])
            or (after_event is not None and after_event > position["event_cursor"])
        ):
            await socket.close(code=1008)
            return
        await socket.accept()
        await send_ball_stream(
            socket, conn, match_id, position["latest"] if since is None else since,
            position["event_cursor"] if after_event is None else after_event,
        )


# --- protected match routes ---

@app.post("/api/matches/{match_id}/simulate")
async def simulate_admin(
    match_id: str,
    _admin: UserModel = Depends(get_current_admin),
    conn=Depends(database),
) -> BallRecord:
    """Persist one delivery through the same generator used by the automatic demo."""
    return BallRecord(**dict(await generate_delivery(conn, match_id)))


@app.post("/api/matches/{match_id}/predictions", status_code=201)
async def submit_prediction(
    match_id: str,
    prediction: PredictionRequest,
    current: UserModel = Depends(get_current_fan),
    conn=Depends(database),
) -> PredictionReceipt:
    return await create_prediction(conn, match_id, current.id, prediction)


@app.post("/api/matches/{match_id}/chat", status_code=201)
async def match_chat(
    match_id: str, body: ChatRequest, user: UserModel = Depends(get_current_user), conn=Depends(database)
) -> ChatMessage:
    return await post_message(conn, match_id, user, body.text)
