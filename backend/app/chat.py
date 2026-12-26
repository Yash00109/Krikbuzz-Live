from datetime import datetime
from math import ceil
from typing import Annotated

import asyncpg
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

from .auth import UserModel
from .events import publish_event
from .simulator import lock_match


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class ChatMessage(BaseModel):
    id: int
    match_id: str
    user_id: int
    name: str
    text: str
    created_at: datetime


async def post_message(conn: asyncpg.Connection, match_id: str, user: UserModel, text: str) -> ChatMessage:
    async with conn.transaction():
        await lock_match(conn, match_id)
        # One account can post to multiple matches. Lock the user before checking its shared window.
        await conn.fetchval("SELECT id FROM public.users WHERE id=$1 FOR NO KEY UPDATE", user.id)
        retry_after = await conn.fetchval(
            """
            WITH cutoff AS (SELECT clock_timestamp() AS checked_at)
            SELECT extract(epoch FROM (min(created_at) + interval '10 seconds' - checked_at))
            FROM public.chat_messages CROSS JOIN cutoff
            WHERE user_id=$1 AND created_at > checked_at - interval '10 seconds'
            GROUP BY checked_at HAVING count(*) >= 5
            """,
            user.id,
        )
        if retry_after is not None:
            raise HTTPException(
                429, "Chat rate limit: five messages every ten seconds",
                headers={"Retry-After": str(max(1, ceil(retry_after)))},
            )
        row = await conn.fetchrow(
            "INSERT INTO public.chat_messages(match_id, user_id, text) VALUES ($1, $2, $3) "
            "RETURNING id, match_id, user_id, text, created_at",
            match_id, user.id, text,
        )
        message = ChatMessage(name=user.name, **dict(row))
        await publish_event(conn, match_id, "chat", message.model_dump(mode="json"))
        return message
