"""Focused local socket checks. Use a fresh match for replay."""
import argparse
import asyncio
import json
from pathlib import Path
from urllib.request import urlopen

from websockets.asyncio.client import connect


async def check(stage, port, match, log):
    base = f"http://127.0.0.1:{port}/simulator/{match}"
    socket = base.replace("http:", "ws:") + "/ws"

    def http(path):
        with urlopen(f"{base}/{path}", timeout=10) as response:
            return json.load(response)

    if stage == "close":
        offset = log.stat().st_size
        async with connect(socket) as ws:
            assert json.loads(await ws.recv())["type"] == "state"
            assert http("clients")["connected_clients"] == 1
            await ws.close(1000, "close probe")
            assert ws.close_code == 1000
        async with asyncio.timeout(5):
            while http("clients")["connected_clients"]:
                await asyncio.sleep(0.1)
        # Wrangler writes runtime exceptions asynchronously. Inspect this probe's log slice.
        await asyncio.sleep(1)
        with log.open("rb") as stream:
            stream.seek(offset)
            events = stream.read().decode(errors="replace")
        assert f"/simulator/{match}/ws" in events, "No probe traffic in supplied log"
        assert "Method webSocketClose does not exist" not in events
        assert "Uncaught" not in events
        print("Normal close 1000; registry 1 -> 0; no uncaught error in probe log")
        return

    assert http("balls")["seq"] == 0
    assert http("start")["status"] == "started"
    try:
        async with connect(socket) as ws:
            assert json.loads(await ws.recv())["type"] == "state"
            cursor = json.loads(await ws.recv())["ball"]["seq"]
        while http("balls")["seq"] < cursor + 2:
            await asyncio.sleep(0.2)
        boundary = http("balls")["seq"]
        async with connect(f"{socket}?since={cursor}") as ws:
            received = []
            while not received or received[-1]["seq"] <= boundary:
                msg = json.loads(await ws.recv())
                if msg["type"] == "ball":
                    assert msg["seq"] == msg["ball"]["seq"]
                    received.append(msg["ball"])
                else:
                    print("non-ball frame", msg["type"], "seq", msg.get("seq"))
            expected = [b for b in http("balls")["balls"]
                        if cursor < b["seq"] <= received[-1]["seq"]]
            print("cursor", cursor, "boundary", boundary,
                  "expected", [b["seq"] for b in expected],
                  "received", [b["seq"] for b in received])
            assert received == expected, "missed balls must precede newer live balls"
    finally:
        http("stop")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["close", "replay"])
    parser.add_argument("--port", type=int, default=18803)
    parser.add_argument("--match", required=True)
    parser.add_argument("--log", type=Path, help="WRANGLER_LOG_PATH of the active local runtime")
    args = parser.parse_args()
    if args.stage == "close" and not args.log:
        parser.error("close requires --log")
    asyncio.run(asyncio.wait_for(check(args.stage, args.port, args.match, args.log), 40))
