from datetime import datetime
from typing import Annotated

import asyncpg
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
        row = await conn.fetchrow(
            "INSERT INTO public.chat_messages(match_id, user_id, text) VALUES ($1, $2, $3) "
            "RETURNING id, match_id, user_id, text, created_at",
            match_id, user.id, text,
        )
        message = ChatMessage(name=user.name, **dict(row))
        await publish_event(conn, match_id, "chat", message.model_dump(mode="json"))
        return message
