import asyncio
import os
import socket
from contextlib import asynccontextmanager

import pytest
import uvicorn
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

from backend.app.main import app
from backend.tests.test_simulator import simulation_match


pytestmark = pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="requires migrated PostgreSQL")


@asynccontextmanager
async def loopback_server(*, lifespan="off"):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(
            app, lifespan=lifespan, log_level="error", ws="websockets-sansio", timeout_graceful_shutdown=3,
        ))
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    if task.done():
                        task.result()
                        raise RuntimeError("Uvicorn exited before startup")
                    await asyncio.sleep(0.01)
            yield port
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, timeout=6)


def test_websocket_match_and_cursor_validation_and_disconnect(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])

    async def run():
        async with simulation_match() as (_, match_id), simulation_match() as (_, other_id):
            async with loopback_server() as port:
                url = f"ws://127.0.0.1:{port}/ws"
                for query in (
                    "", "?matchId=unknown&since=0", f"?matchId={match_id}&since=-1",
                    f"?matchId={match_id}&since=1", f"?matchId={match_id}&since=0&since=0",
                ):
                    with pytest.raises(InvalidStatus) as error:
                        await connect(url + query)
                    assert error.value.response.status_code == 403

                async with connect(f"{url}?matchId={other_id}&since=0") as other:
                    async with connect(f"{url}?matchId={match_id}&since=0") as first:
                        await asyncio.wait_for(await first.ping(), 2)
                    assert first.close_code == 1000
                    await asyncio.wait_for(await other.ping(), 2)

    asyncio.run(run())
