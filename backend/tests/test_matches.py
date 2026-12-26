import asyncio
import os
from pathlib import Path
from uuid import uuid4

import asyncpg
import httpx
import pytest

from backend.app.main import app


pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"), reason="requires migrated local PostgreSQL"
)


async def list_matches():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/matches", follow_redirects=False)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"matches"}
    return body["matches"]


def test_matches_list_includes_demo_and_other_stored_matches(monkeypatch):
    url = os.environ["TEST_DATABASE_URL"]
    monkeypatch.setenv("DATABASE_URL", url)

    async def run():
        match_id = f"test-{uuid4().hex}"
        conn = await asyncpg.connect(url)
        try:
            await conn.execute(
                "INSERT INTO public.matches (id, name) VALUES ($1, $2)", match_id, "Test Match"
            )
            matches = await list_matches()
            assert [match for match in matches if match["id"] == "demo"] == [
                {"id": "demo", "name": "Demo Match"}
            ]
            assert {"id": match_id, "name": "Test Match"} in matches
            assert [match["id"] for match in matches] == sorted(match["id"] for match in matches)
        finally:
            await conn.execute("DELETE FROM public.matches WHERE id = $1", match_id)
            await conn.close()

    asyncio.run(run())


def test_matches_migration_is_idempotent_and_demo_survives_reconnect(monkeypatch):
    url = os.environ["TEST_DATABASE_URL"]
    monkeypatch.setenv("DATABASE_URL", url)
    migration_path = Path(__file__).resolve().parents[1] / "migrations" / "003_matches.sql"
    migration = migration_path.read_text(encoding="utf-8")

    async def run():
        first_listing = await list_matches()
        assert {"id": "demo", "name": "Demo Match"} in first_listing

        migration_query = "SELECT applied_at FROM public.schema_migrations WHERE version = 3"
        conn = await asyncpg.connect(url)
        try:
            applied_at = await conn.fetchval(migration_query)
            assert applied_at is not None
            await conn.execute(migration)
            await conn.execute(migration)
        finally:
            await conn.close()

        conn = await asyncpg.connect(url)
        try:
            assert await conn.fetchval(
                "SELECT count(*) FROM public.matches WHERE id = 'demo'"
            ) == 1
            assert await conn.fetchval(migration_query) == applied_at
        finally:
            await conn.close()

        assert await list_matches() == first_listing

    asyncio.run(run())
