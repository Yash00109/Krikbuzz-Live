import asyncio
import json
import os
import socket
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import datetime, timezone
from statistics import median
from uuid import uuid4

import asyncpg
import httpx
import pytest
import uvicorn
from fastapi import WebSocket
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

from backend.app import simulator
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


@pytest.mark.skipif(os.getenv("RUN_LOCAL_LIVE_CHECK") != "1", reason="requires an empty demo in a disposable database")
def test_demo_fan_journey_and_50_client_loopback(monkeypatch):
    database_url = os.environ["TEST_DATABASE_URL"]
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setattr(simulator.random, "choice", lambda _: 1)

    async def run():
        conn = await asyncpg.connect(database_url)
        try:
            assert not await conn.fetchval("SELECT EXISTS (SELECT 1 FROM public.balls WHERE match_id='demo')")
            async with loopback_server(lifespan="on") as port, httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{port}", timeout=5,
            ) as http:
                url = f"ws://127.0.0.1:{port}/ws?matchId=demo"
                async with connect(url + "&since=0") as first:
                    assert (await receive_ball(first))["seq"] == 1

                credentials = {"email": f"e2e-{uuid4().hex}@example.com", "password": "local-test-password"}
                signup_body = credentials | {"name": "Loopback Fan"}
                invalid = await http.post("/api/auth/signup", json=signup_body | {"role": "admin"})
                assert invalid.status_code == 422 and credentials["password"] not in invalid.text
                signup = await http.post("/api/auth/signup", json=signup_body)
                assert signup.status_code == 201
                login = await http.post("/api/auth/login", json=credentials)
                assert login.status_code == 200
                identity = login.json()
                assert set(identity) == {"token", "user"}
                assert set(identity["user"]) == {"id", "email", "name", "role"}
                assert identity["user"]["role"] == "fan"
                headers = {"Authorization": f"Bearer {identity['token']}"}
                assert (await http.post("/api/matches/demo/simulate", headers=headers)).status_code == 403

                prediction = {"innings": 1, "over": 2, "bucket": "6-10"}
                route = "/api/matches/demo/predictions"
                receipt = await http.post(route, headers=headers, json=prediction)
                assert receipt.status_code == 201
                assert receipt.json()["cycle_id"] == 1

                baseline = await conn.fetchval("SELECT max(seq) FROM public.balls WHERE match_id='demo'")
                expected = list(range(baseline + 1, baseline + 5))

                async def sample(peer):
                    sequences, lags = [], []
                    for _ in expected:
                        ball = json.loads(await asyncio.wait_for(peer.recv(), 5))
                        assert ball["type"] == "ball" and ball["match_id"] == "demo"
                        sequences.append(ball["seq"])
                        lags.append((datetime.now(timezone.utc) - datetime.fromisoformat(ball["timestamp"])).total_seconds())
                    return sequences, lags

                async with AsyncExitStack() as stack:
                    peers = await asyncio.gather(*(
                        stack.enter_async_context(connect(f"{url}&since={baseline}")) for _ in range(50)
                    ))
                    samples = await asyncio.gather(*(sample(peer) for peer in peers))
                missing = sum(len(set(expected) - set(seqs)) for seqs, _ in samples)
                duplicates = sum(len(seqs) - len(set(seqs)) for seqs, _ in samples)
                reversed_pairs = sum(sum(a > b for a, b in zip(seqs, seqs[1:])) for seqs, _ in samples)
                lags = sorted(lag for _, peer_lags in samples for lag in peer_lags)
                print(
                    f"Loopback fan-out: 50 clients, {len(expected)} balls each, {len(lags)} frames, "
                    f"missing={missing}, duplicates={duplicates}, out_of_order={reversed_pairs}, "
                    f"median={median(lags) * 1000:.1f}ms, p95={lags[189] * 1000:.1f}ms, "
                    f"max={max(lags) * 1000:.1f}ms"
                )
                assert all(seqs == expected for seqs, _ in samples)
                assert max(lags) < 1.0

                async with connect(url + "&since=1") as rejoined:
                    for seq in range(2, 13):
                        ball = json.loads(await asyncio.wait_for(rejoined.recv(), 5))
                        assert ball["seq"] == seq
                        if seq == 7:
                            locked = await http.post(route, headers=headers, json=prediction)
                            assert locked.status_code == 409 and "unstarted" in locked.json()["detail"]

                score = await conn.fetchrow(
                    "SELECT points, actual_bucket FROM public.predictions WHERE id=$1", receipt.json()["id"]
                )
                assert tuple(score) == (10, "6-10")
                stamps = await conn.fetch(
                    'SELECT "timestamp" FROM public.balls WHERE match_id=\'demo\' AND seq<=12 ORDER BY seq'
                )
                gaps = [(b["timestamp"] - a["timestamp"]).total_seconds() for a, b in zip(stamps, stamps[1:])]
                print(f"Demo generation gaps for seq 1–12 (s): {gaps}")
        finally:
            await conn.close()

    asyncio.run(run())
