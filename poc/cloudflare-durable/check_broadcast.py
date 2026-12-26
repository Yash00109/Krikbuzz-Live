"""Run 'before' and 'after' around a full local Wrangler restart."""
import argparse
import asyncio
import json
import statistics
import time
from collections import Counter
from contextlib import AsyncExitStack
from pathlib import Path
from urllib.request import urlopen

from websockets.asyncio.client import connect


def gaps(times):
    return [round((b - a) * 1000) for a, b in zip(times, times[1:])]


async def check(args):
    base = f"http://127.0.0.1:{args.port}/simulator/{args.match}"

    def http(path):
        with urlopen(f"{base}/{path}", timeout=20) as response:
            return json.load(response)

    initial = http("balls")
    if args.stage == "before":
        if initial["seq"] or http("alarm")["running"]:
            raise ValueError("Use a fresh match and persistence path")
    else:
        previous = json.loads(args.checkpoint.read_text())
        assert previous and initial["balls"][:len(previous)] == previous
        print("Persisted prefix through", previous[-1]["seq"])

    async with AsyncExitStack() as stack:
        sockets = [await stack.enter_async_context(connect(
            base.replace("http:", "ws:") + "/ws", ping_interval=None
        )) for _ in range(3)]
        states = [json.loads(await asyncio.wait_for(ws.recv(), 10)) for ws in sockets]
        assert all(s["type"] == "state" for s in states)
        if args.stage == "before":
            assert http("start")["status"] == "started"
        target = max(s["seq"] for s in states) + 8

        async def receive(ws):
            frames, times = [], []
            async with asyncio.timeout(35):
                while not frames or frames[-1]["seq"] < target:
                    frame = json.loads(await ws.recv())
                    if frame["type"] == "ball":
                        assert frame["seq"] == frame["ball"]["seq"]
                        frames.append(frame["ball"])
                        times.append(time.perf_counter())
            return frames, times

        readings = await asyncio.gather(*(receive(ws) for ws in sockets))
        history = http("balls")["balls"]
        for client, ((frames, times), state) in enumerate(zip(readings, states), 1):
            expected = [b for b in history if state["seq"] < b["seq"] <= target]
            seq = [b["seq"] for b in frames]
            missing = sorted(set(range(state["seq"] + 1, target + 1)) - set(seq))
            duplicates = [n for n, count in Counter(seq).items() if count > 1]
            reversed_pairs = [(a, b) for a, b in zip(seq, seq[1:]) if b < a]
            print(client, seq, "missing", missing, "duplicates", duplicates,
                  "out_of_order", reversed_pairs, "receipt_ms", gaps(times))
            assert not (missing or duplicates or reversed_pairs) and frames == expected
        window = [b for b in history if target - 8 < b["seq"] <= target]
        intervals = gaps([b["timestamp"] for b in window])
        print("steady generation ms", intervals, "median", statistics.median(intervals))
        if args.stage == "before":
            args.checkpoint.write_text(json.dumps(history))
        else:
            boundary = history[len(previous)-1:window[0]["seq"]]
            print("restart window from seq", boundary[0]["seq"], "through",
                  boundary[-1]["seq"], "generation ms", gaps([b["timestamp"] for b in boundary]))
            http("stop")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["before", "after"])
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--port", type=int, default=18803)
    parser.add_argument("--match", default="demo")
    asyncio.run(check(parser.parse_args()))
