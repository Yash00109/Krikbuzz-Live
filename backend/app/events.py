import json

import asyncpg


async def publish_event(conn: asyncpg.Connection, match_id: str, kind: str, payload: dict, *, after_seq=0):
    """Append a committed event. The caller holds the match row lock."""
    await conn.execute(
        "INSERT INTO public.match_events(match_id, kind, after_seq, payload) VALUES ($1, $2, $3, $4)",
        match_id, kind, after_seq, json.dumps(payload),
    )


async def events_after(conn: asyncpg.Connection, match_id: str, cursor: int):
    return await conn.fetch(
        "SELECT id, kind, after_seq, payload FROM public.match_events "
        "WHERE match_id=$1 AND id>$2 ORDER BY id LIMIT 256",
        match_id, cursor,
    )
