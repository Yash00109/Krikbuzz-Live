import { useEffect, useState } from "react";

type Ball = {
  type: "ball"; seq: number; cycle_id: number; innings: number; over_number: number;
  batter: string; bowler: string; batter_runs: number; extra_runs: number;
  extra_type: string | null; is_wicket: boolean; commentary?: string;
};
type Update = { type: "commentary"; event_id: number; seq: number; text: string }
  | { type: "chat" | "leaderboard"; event_id: number };

export function DeliveryFeed() {
  const [balls, setBalls] = useState<Ball[]>([]);
  const [status, setStatus] = useState("Connecting…");

  useEffect(() => {
    let cursor = 0;
    let eventCursor = 0;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    let socket: WebSocket;
    function connect() {
      const url = new URL("/ws", import.meta.env.VITE_WS_ORIGIN || location.origin);
      url.protocol = ["https:", "wss:"].includes(url.protocol) ? "wss:" : "ws:";
      url.search = new URLSearchParams({
        matchId: "demo", since: String(cursor), afterEvent: String(eventCursor),
      }).toString();
      socket = new WebSocket(url);
      socket.onopen = () => setStatus("Connected");
      socket.onmessage = ({ data }) => {
        if (!active || socket.readyState !== WebSocket.OPEN) return;
        let frame: Ball | Update;
        try { frame = JSON.parse(data); } catch { socket.close(); return; }
        if (frame.type === "ball") {
          if (frame.seq <= cursor) return;
          if (frame.seq !== cursor + 1) {
            socket.close(); // Reopen at the last contiguous delivery for server-side replay.
            return;
          }
          cursor = frame.seq;
          setBalls(previous => [frame, ...previous.slice(0, 49)]);
        } else if (Number.isSafeInteger(frame.event_id) && frame.event_id > eventCursor) {
          if (frame.type === "commentary") {
            setBalls(previous => previous.map(ball => ball.seq === frame.seq
              ? { ...ball, commentary: frame.text } : ball));
          }
          eventCursor = frame.event_id;
        }
      };
      socket.onclose = () => {
        if (!active) return;
        setStatus("Reconnecting…");
        timer = setTimeout(connect, 1000);
      };
    }
    connect();
    return () => {
      active = false;
      clearTimeout(timer);
      socket.onopen = null;
      socket.close();
    };
  }, []);

  return <section className="panel feed" aria-labelledby="feed-title">
    <div className="feed-header"><h2 id="feed-title">Ball by ball</h2><span role="status">{status}</span></div>
    {!balls.length && <p>Waiting for deliveries.</p>}
    <ol aria-label="Latest 50 deliveries">
      {balls.map(ball => <li key={ball.seq} data-seq={ball.seq}>
        <div className="ball-meta">#{ball.seq} · Cycle {ball.cycle_id} · Innings {ball.innings} · Over {ball.over_number}</div>
        <strong>{ball.bowler} to {ball.batter}</strong>
        <span> · {ball.batter_runs + ball.extra_runs} runs{ball.is_wicket && " · Wicket"}</span>
        {ball.extra_runs > 0 && <span> · {ball.extra_runs} extras ({ball.extra_type})</span>}
        {ball.commentary && <p>{ball.commentary}</p>}
      </li>)}
    </ol>
  </section>;
}
