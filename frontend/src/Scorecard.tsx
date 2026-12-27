import { useEffect, useState } from "react";
import { request } from "./api";

type Facts = {
  name: string; cycle_id: number; innings: number; last_seq: number;
  score: { total_runs: number; wickets: number; overs: string; run_rate: number };
};

export function Scorecard() {
  const [facts, setFacts] = useState<Facts | null>(null);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const next = await request<Facts>("/api/matches/demo/facts", {
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(8000)]),
        });
        if (!controller.signal.aborted) {
          setFacts(next);
          setOffline(false);
        }
      } catch {
        if (!controller.signal.aborted) setOffline(true);
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(refresh, 2000);
      }
    }
    void refresh();
    return () => { controller.abort(); clearTimeout(timer); };
  }, []);

  return <section className="panel scorecard" aria-labelledby="match-title">
    <div className="score-header">
      <h2 id="match-title">{facts?.name ?? "Demo Match"}</h2>
      <span role="status">{offline ? "Updates interrupted" : facts ? "Live score" : "Connecting…"}</span>
    </div>
    {facts ? <>
      <p>Cycle {facts.cycle_id} · Innings {facts.innings}</p>
      <strong className="total" aria-label={`${facts.score.total_runs} runs for ${facts.score.wickets} wickets`}>
        {facts.score.total_runs}/{facts.score.wickets}
      </strong>
      <dl className="metrics">
        <div><dt>Overs</dt><dd>{facts.score.overs}</dd></div>
        <div><dt>Run rate</dt><dd>{facts.score.run_rate.toFixed(2)}</dd></div>
      </dl>
      {!facts.last_seq && <p>Waiting for the first delivery.</p>}
    </> : <p>{offline ? "Score unavailable. Retrying…" : "Loading score…"}</p>}
  </section>;
}
