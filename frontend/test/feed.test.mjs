import assert from "node:assert/strict";
import { test } from "node:test";
import { withBrowser } from "./support.mjs";

const options = { skip: !process.env.TEST_DATABASE_URL, timeout: 45000 };

test("feed renders a real persisted delivery", options, async () => {
  await withBrowser(async ({ page, origin, apiOrigin }) => {
    await page.goto(origin);
    const item = page.locator(".feed li").first();
    await item.waitFor();
    const seq = Number(await item.getAttribute("data-seq"));
    const { balls } = await (await fetch(`${apiOrigin}/api/matches/demo/balls?since=${seq - 1}`)).json();
    assert.equal(balls[0].seq, seq);
    const content = await page.locator(`.feed li[data-seq="${seq}"]`).textContent();
    assert.ok(content.includes(`${balls[0].bowler} to ${balls[0].batter}`));
  });
});

test("feed resumes both cursors after a gap and an interrupted connection", options, async () => {
  await withBrowser(async ({ page, origin }) => {
    const connections = [];
    const ball = seq => JSON.stringify({
      type: "ball", seq, cycle_id: 1, innings: 1, over_number: 1,
      bowler: "Bowler", batter: "Batter", batter_runs: 1, extra_runs: 0, is_wicket: false,
    });
    await page.routeWebSocket(/\/ws\?/, ws => {
      const params = new URL(ws.url()).searchParams;
      connections.push([params.get("since"), params.get("afterEvent")]);
      if (connections.length === 1) {
        ws.send(ball(1));
        ws.send(JSON.stringify({ type: "commentary", event_id: 5, seq: 1, text: "Single." }));
        ws.send(ball(3)); // Deliberately withhold 2.
      } else if (connections.length === 2) {
        ws.send(ball(1)); // Duplicate at the replay boundary.
        ws.send(ball(2));
        ws.send(ball(3));
        ws.close({ code: 1001, reason: "Test interruption" });
      } else {
        ws.send(JSON.stringify({ type: "commentary", event_id: 6, seq: 2, text: "Late update." }));
        ws.send(ball(4));
      }
    });
    await page.goto(origin);
    await page.getByText("Late update.", { exact: true }).waitFor();
    await page.locator('.feed li[data-seq="4"]').waitFor();
    assert.deepEqual(connections, [["0", "0"], ["1", "5"], ["3", "5"]]);
    assert.deepEqual(await page.locator(".feed li").evaluateAll(items => items.map(i => i.dataset.seq)),
      ["4", "3", "2", "1"]);
    assert.ok((await page.locator('.feed li[data-seq="2"]').textContent()).includes("Late update."));
  });
});
