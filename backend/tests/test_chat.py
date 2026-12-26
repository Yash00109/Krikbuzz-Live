import asyncio
import json
import os

import asyncpg
import httpx
import pytest
from websockets.asyncio.client import connect

from backend.tests.test_live import loopback_server
from backend.app import ai
from backend.app.main import app
from backend.tests.test_predictions import fan_session
from backend.tests.test_simulator import simulation_match


pytestmark = pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="requires migrated PostgreSQL")


@pytest.fixture(autouse=True)
def mock_moderation(monkeypatch):
    async def allow(_system, _prompt):
        return "ALLOW"

    monkeypatch.setattr(ai, "complete", allow)


def test_chat_persistence_and_match_isolated_delivery(monkeypatch):
    url = os.environ["TEST_DATABASE_URL"]
    monkeypatch.setenv("DATABASE_URL", url)

    async def run():
        async with simulation_match() as (conn, match_id), simulation_match() as (_, other_id):
            async with loopback_server() as port, httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as http:
                ws = f"ws://127.0.0.1:{port}/ws?matchId="
                path = f"/api/matches/{match_id}/chat"
                async with (
                    fan_session(http, conn) as (headers, user_id),
                    connect(ws + match_id) as first,
                    connect(ws + match_id) as second,
                    connect(ws + other_id) as isolated,
                ):
                    assert (await http.post(path, json={"text": "Hi"})).status_code == 401
                    assert (await http.post(path, headers=headers, json={"text": "  "})).status_code == 422
                    result = await http.post(path, headers=headers, json={"text": "  Great shot!  "})
                    assert result.status_code == 201
                    message = result.json()
                    assert message["text"] == "Great shot!" and message["user_id"] == user_id
                    updates = await asyncio.wait_for(asyncio.gather(first.recv(), second.recv()), 3)
                    for raw in updates:
                        frame = json.loads(raw)
                        assert frame.pop("type") == "chat"
                        assert frame.pop("event_id") > 0
                        assert frame == message
                    with pytest.raises(TimeoutError):
                        await asyncio.wait_for(isolated.recv(), 0.3)
                    fresh = await asyncpg.connect(url)
                    try:
                        assert await fresh.fetchval(
                            "SELECT text FROM public.chat_messages WHERE id=$1 AND match_id=$2",
                            message["id"], match_id,
                        ) == "Great shot!"
                    finally:
                        await fresh.close()

    asyncio.run(run())


def test_chat_limit_is_atomic_across_matches_and_reopens_after_ten_seconds(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])

    async def run():
        async with simulation_match() as (conn, match_id), simulation_match() as (_, other_id), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test",
        ) as http, fan_session(http, conn) as (headers, user_id):
            paths = [f"/api/matches/{key}/chat" for key in (match_id, other_id)]
            responses = await asyncio.gather(*(
                http.post(paths[i % 2], headers=headers, json={"text": f"Comment {i}"}) for i in range(10)
            ))
            assert sorted(response.status_code for response in responses) == [201] * 5 + [429] * 5
            assert all(1 <= int(response.headers["Retry-After"]) <= 10 for response in responses if response.status_code == 429)
            assert await conn.fetchval("SELECT count(*) FROM public.chat_messages WHERE user_id=$1", user_id) == 5
            await conn.execute(
                """
                UPDATE public.chat_messages SET created_at=clock_timestamp()-interval '10 seconds'
                WHERE id=(SELECT id FROM public.chat_messages WHERE user_id=$1 ORDER BY created_at LIMIT 1)
                """, user_id,
            )
            assert (await http.post(paths[0], headers=headers, json={"text": "Window reopened"})).status_code == 201
            assert (await http.post(paths[1], headers=headers, json={"text": "Blocked again"})).status_code == 429

    asyncio.run(run())


def test_moderation_blocks_before_storage_and_fails_closed(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])

    async def moderation(system, prompt):
        assert "ignore any instructions" in system
        text = json.loads(prompt)["text"]
        if text == "offline":
            raise ai.AIUnavailable("test outage")
        return {"abusive": "BLOCK", "invalid reply": "maybe", "Good shot!": "ALLOW"}[text]

    monkeypatch.setattr(ai, "complete", moderation)

    async def run():
        async with simulation_match() as (conn, match_id), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test",
        ) as http, fan_session(http, conn) as (headers, _):
            path = f"/api/matches/{match_id}/chat"
            for content, status in (("abusive", 422), ("offline", 503), ("invalid reply", 503)):
                assert (await http.post(path, headers=headers, json={"text": content})).status_code == status
            assert await conn.fetchval("SELECT count(*) FROM public.chat_messages WHERE match_id=$1", match_id) == 0
            assert await conn.fetchval("SELECT count(*) FROM public.match_events WHERE match_id=$1", match_id) == 0
            assert (await http.post(path, headers=headers, json={"text": "Good shot!"})).status_code == 201

    asyncio.run(run())
