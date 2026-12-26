import asyncio
import json
import os
import socket
from contextlib import asynccontextmanager

import pytest
import uvicorn
from fastapi import WebSocket
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

from backend.app.balls import record_ball
from backend.app.main import app
from backend.app.simulator import generate_delivery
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


async def receive_ball(peer):
    return json.loads(await asyncio.wait_for(peer.recv(), 3))


def test_committed_live_balls_are_ordered_and_match_isolated(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])

    async def run():
        waiting, release = asyncio.Event(), asyncio.Event()
        original_send = WebSocket.send_json

        async def delay_one_peer(ws, data):
            if ws.query_params.get("slow"):
                waiting.set()
                await release.wait()
            await original_send(ws, data)

        monkeypatch.setattr(WebSocket, "send_json", delay_one_peer)
        async with simulation_match() as (conn, match_id), simulation_match() as (other_conn, other_id):
            async with loopback_server() as port:
                url = f"ws://127.0.0.1:{port}/ws?matchId="
                async with (
                    connect(url + match_id + "&slow=1") as slow,
                    connect(url + match_id) as first,
                    connect(url + match_id) as second,
                    connect(url + other_id) as isolated,
                ):
                    try:
                        for _ in range(3):
                            await generate_delivery(conn, match_id)
                        await generate_delivery(other_conn, other_id)
                        await asyncio.wait_for(waiting.wait(), 3)
                        for peer in (first, second):
                            balls = [await receive_ball(peer) for _ in range(3)]
                            assert [(b["type"], b["match_id"], b["seq"]) for b in balls] == [
                                ("ball", match_id, seq) for seq in (1, 2, 3)
                            ]
                        assert (await receive_ball(isolated))["match_id"] == other_id
                        with pytest.raises(TimeoutError):
                            await asyncio.wait_for(isolated.recv(), 0.3)
                    finally:
                        release.set()
                    assert (await receive_ball(slow))["seq"] == 1

    asyncio.run(run())


def test_replay_over_500_deliveries_with_new_writes_during_replay(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])

    async def run():
        release = asyncio.Event()
        paused = asyncio.Event()
        original_send = WebSocket.send_json

        async def pause_after_first(ws, data):
            await original_send(ws, data)
            if ws.query_params.get("since") == "0" and data["seq"] == 1:
                paused.set()
                await release.wait()

        monkeypatch.setattr(WebSocket, "send_json", pause_after_first)
        async with simulation_match() as (conn, match_id):
            async with conn.transaction():
                for _ in range(520):
                    await record_ball(
                        conn, match_id=match_id, cycle_id=1, innings=1, over_number=1,
                        batter="A", bowler="B", batter_runs=1, is_legal=True, is_wicket=False,
                    )
            async with loopback_server() as port:
                url = f"ws://127.0.0.1:{port}/ws?matchId={match_id}"
                async with connect(url + "&since=0") as peer:
                    received = [await receive_ball(peer)]
                    try:
                        await asyncio.wait_for(paused.wait(), 3)
                        for _ in range(3):
                            await generate_delivery(conn, match_id)
                    finally:
                        release.set()
                    for _ in range(522):
                        received.append(await receive_ball(peer))
                    assert [ball["seq"] for ball in received] == list(range(1, 524))
                    assert all(ball["type"] == "ball" and ball["match_id"] == match_id for ball in received)
                    with pytest.raises(TimeoutError):
                        await asyncio.wait_for(peer.recv(), 0.3)
                async with connect(url + "&since=520") as reconnected:
                    assert [(await receive_ball(reconnected))["seq"] for _ in range(3)] == [521, 522, 523]

    asyncio.run(run())
