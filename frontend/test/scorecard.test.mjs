import assert from "node:assert/strict";
import { test } from "node:test";
import { withBrowser } from "./support.mjs";

test("scorecard matches stored facts and retains the last score across an outage", {
  skip: !process.env.TEST_DATABASE_URL, timeout: 45000,
}, async () => {
  await withBrowser(async ({ page, origin }) => {
    const path = "**/api/matches/demo/facts";
    const first = page.waitForResponse(r => r.url().endsWith("/demo/facts"));
    await page.goto(origin);
    const facts = await (await first).json();
    const card = page.getByRole("region", { name: facts.name });
    await card.getByText(`${facts.score.total_runs}/${facts.score.wickets}`, { exact: true }).waitFor();
    await card.getByText(`Cycle ${facts.cycle_id} · Innings ${facts.innings}`).waitFor();
    await page.route(path, route => route.fulfill({ status: 503, json: {} }));
    await card.getByText("Updates interrupted").waitFor();
    assert.equal(await card.locator(".total").textContent(), `${facts.score.total_runs}/${facts.score.wickets}`);
    await page.unroute(path);
    await card.getByText("Live score").waitFor();
  });
});
