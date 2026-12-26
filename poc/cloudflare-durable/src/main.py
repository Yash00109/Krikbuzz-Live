import json
import time
from urllib.parse import parse_qs, urlparse
from js import WebSocketPair
from workers import WorkerEntrypoint, DurableObject, Response


class MatchSimulator(DurableObject):
    def __init__(self, state, env):
        super().__init__(state, env)
        self.state = state
        self.env = env
        self.ball_interval = 2500  # milliseconds between intended deliveries

    async def _load_state(self):
        # Load persistent state from storage
        data = await self.state.storage.get("match_state")
        self.next_due_ms = data.get("next_due_ms", 0) if data else 0
        if data:
            self.balls = data.get("balls", [])
            self.seq = data.get("seq", 0)
            self.running = data.get("running", False)
        else:
            self.balls = []
            self.seq = 0
            self.running = False
        print(f"_load_state: balls={len(self.balls)}, seq={self.seq}, running={self.running}")

    async def _save_state(self):
        # Save persistent state to storage
        state = {
            "balls": self.balls,
            "seq": self.seq,
            "running": self.running,
            "next_due_ms": self.next_due_ms,
        }
        await self.state.storage.put("match_state", state)

    def _get_path(self, request):
        # In Python Workers, request.url can be a string
        url_str = request.url if isinstance(request.url, str) else str(request.url)
        parsed = urlparse(url_str)
        return parsed.path

    async def fetch(self, request):
        # Load state at the start of each request
        print(f"fetch() called for request")
        await self._load_state()
        print(f"fetch() after _load_state: balls={len(self.balls)}, seq={self.seq}")

        # Handle the case where request.url might be a string
        url_str = request.url if isinstance(request.url, str) else str(request.url)
        parsed = urlparse(url_str)
        path = parsed.path

        # Debug: print path
        print(f"MatchSimulator fetch: path={path}")

        # The path includes the /simulator/{match_id}/ prefix, so we need to strip it
        # path format: /simulator/{match_id}/{endpoint}
        parts = path.split("/")
        if len(parts) >= 4 and parts[1] == "simulator":
            endpoint = "/" + "/".join(parts[3:])
        else:
            endpoint = path

        if endpoint == "/ws":
            return await self.handle_websocket(request)
        elif endpoint == "/start":
            return await self.start_simulator()
        elif endpoint == "/stop":
            return await self.stop_simulator()
        elif endpoint == "/balls":
            return Response(json.dumps({"balls": self.balls, "seq": self.seq}), headers={"Content-Type": "application/json"})
        elif endpoint == "/clients":
            return Response(json.dumps({"connected_clients": len(self.state.getWebSockets())}), headers={"Content-Type": "application/json"})
        elif endpoint == "/alarm":
            # Check alarm status
            current_alarm = await self.state.storage.getAlarm()
            return Response(json.dumps({"running": self.running, "current_alarm": current_alarm, "seq": self.seq}), headers={"Content-Type": "application/json"})
        elif endpoint == "/trigger-alarm":
            # Manually trigger alarm handler for testing
            await self.alarm()
            return Response(json.dumps({"status": "alarm triggered", "seq": self.seq}), headers={"Content-Type": "application/json"})

        return Response("Not found", status=404)

    async def handle_websocket(self, request):
        upgrade_header = request.headers.get("Upgrade")
        if not upgrade_header or upgrade_header.lower() != "websocket":
            return Response("Expected WebSocket upgrade", status=400)

        cursors = parse_qs(urlparse(str(request.url)).query, keep_blank_values=True).get("since")
        since = None
        if cursors is not None:
            try:
                if len(cursors) != 1:
                    raise ValueError
                since = int(cursors[0])
            except ValueError:
                return Response("Invalid replay cursor", status=400)
            if not 0 <= since <= self.seq:
                return Response("Replay cursor outside match sequence", status=400)
            if self.balls and since < self.balls[0]["seq"] - 1:
                return Response("Replay cursor older than retained history", status=410)

        # Create a WebSocket pair
        client, server = WebSocketPair.new().object_values()

        # Accept the WebSocket connection
        self.state.acceptWebSocket(server)

        # Registration and replay run without yielding. A broadcast for any
        # delivery already represented by this snapshot must skip this socket.
        server.serializeAttachment(self.seq)
        if since is None:
            server.send(json.dumps({"type": "state", "seq": self.seq, "balls": self.balls}))
        else:
            for ball in self.balls:
                if ball["seq"] > since:
                    server.send(self._ball_frame(ball))

        # Return the client-side WebSocket in the response
        return Response(None, status=101, web_socket=client)

    @staticmethod
    def _ball_frame(ball):
        return json.dumps({"type": "ball", "seq": ball["seq"], "ball": ball})

    async def webSocketMessage(self, ws, message):
        try:
            data = json.loads(message)
            if data.get("type") == "ping":
                ws.send(json.dumps({"type": "pong", "timestamp": time.time()}))
        except Exception:
            pass

    async def webSocketClose(self, ws, code, reason, wasClean):
        # Complete the closing handshake. Abnormal disconnects have no reply frame.
        if code not in (1005, 1006, 1015):
            ws.close(code, reason)
        else:
            ws.close()

    async def start_simulator(self):
        if self.running:
            return Response(json.dumps({"status": "already running"}), headers={"Content-Type": "application/json"})

        self.running = True
        alarm_time = int(time.time() * 1000) + self.ball_interval
        self.next_due_ms = alarm_time
        await self.state.storage.setAlarm(alarm_time)
        # Save state
        await self._save_state()
        # Check if alarm was set
        current_alarm = await self.state.storage.getAlarm()
        return Response(json.dumps({"status": "started", "alarm_set": alarm_time, "current_alarm": current_alarm}), headers={"Content-Type": "application/json"})

    async def stop_simulator(self):
        self.running = False
        await self._save_state()
        return Response(json.dumps({"status": "stopped"}), headers={"Content-Type": "application/json"})

    async def alarm(self):
        await self._load_state()
        print(f"alarm() called, running={self.running}")
        if not self.running:
            print("alarm: not running, returning")
            return

        # Generate a ball
        self.seq += 1
        runs = [0, 1, 2, 3, 4, 6, 7][self.seq % 7]  # pseudo-random
        is_wicket = self.seq % 20 == 0
        is_extra = self.seq % 15 == 0

        ball = {
            "seq": self.seq,
            "runs": runs,
            "is_wicket": is_wicket,
            "is_extra": is_extra,
            "timestamp": time.time(),
        }

        self.balls.append(ball)
        print(f"alarm: generated ball seq={self.seq}")

        # Keep only last 500 balls
        if len(self.balls) > 500:
            self.balls = self.balls[-500:]

        # Anchor to the intended grid. Skip elapsed slots after a late wakeup.
        now_ms = int(time.time() * 1000)
        due = self.next_due_ms or now_ms
        periods = max(1, (now_ms - due) // self.ball_interval + 1)
        self.next_due_ms = due + periods * self.ball_interval
        await self._save_state()
        await self.state.storage.setAlarm(self.next_due_ms)

        # Broadcast the persisted delivery to currently accepted sockets.
        message = self._ball_frame(ball)
        for ws in self.state.getWebSockets():
            try:
                last_seq = ws.deserializeAttachment()
                if last_seq is None or ball["seq"] > last_seq:
                    ws.send(message)
                    ws.serializeAttachment(ball["seq"])
            except Exception:
                pass



class Default(WorkerEntrypoint):
    async def fetch(self, request):
        # Handle the case where request.url might be a string
        url_str = request.url if isinstance(request.url, str) else str(request.url)
        parsed = urlparse(url_str)
        path = parsed.path

        print(f"Worker fetch: path={path}, url_str={url_str}")

        if path == "/api/health":
            print("Worker: health endpoint")
            return Response(json.dumps({"status": "ok"}), headers={"Content-Type": "application/json"})

        # Route to Durable Object
        if path.startswith("/simulator/"):
            parts = path.split("/")
            # path format: /simulator/{match_id}/{endpoint}
            # parts = ["", "simulator", "demo", "balls"]
            if len(parts) >= 3:
                match_id = parts[2]
            else:
                match_id = "demo"
            print(f"Worker routing to DO: match_id={match_id}, path={path}")
            stub = self.env.MATCH_SIMULATOR.idFromName(match_id)
            obj = self.env.MATCH_SIMULATOR.get(stub)
            return await obj.fetch(request)

        print(f"Worker: not found path={path}")
        return Response("Not found", status=404)
