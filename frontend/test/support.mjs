import { spawn } from "node:child_process";
import { once } from "node:events";
import { createServer as createSocket } from "node:net";
import { resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { chromium } from "playwright";
import { createServer as createVite } from "vite";

export async function withBrowser(verify, viewport = { width: 390, height: 844 }) {
  const root = resolve(import.meta.dirname, "..");
  const probe = createSocket().listen(0, "127.0.0.1");
  await once(probe, "listening");
  const { port } = probe.address();
  await new Promise((done) => probe.close(done));
  const apiOrigin = `http://127.0.0.1:${port}`;
  process.env.VITE_API_ORIGIN = apiOrigin;
  process.env.VITE_WS_ORIGIN = `ws://127.0.0.1:${port}`;
  const vite = await createVite({ root, server: { host: "127.0.0.1", port: 0 }, logLevel: "error" });
  await vite.listen();
  const origin = `http://127.0.0.1:${vite.httpServer.address().port}`;
  const backend = spawn(process.env.PYTHON ?? "python", [
    "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", String(port),
    "--log-level", "error",
  ], {
    cwd: resolve(root, ".."),
    env: {
      ...process.env, DATABASE_URL: process.env.TEST_DATABASE_URL, FRONTEND_ORIGINS: origin,
      AI_COMMENTARY_ENABLED: "0",
    },
    stdio: "inherit", windowsHide: true,
  });
  let browser;
  try {
    for (let attempt = 0; ; attempt++) {
      const ready = await fetch(`${apiOrigin}/api/health`).then((r) => r.ok).catch(() => false);
      if (ready) break;
      if (attempt === 100 || backend.exitCode !== null) throw new Error("Local API failed to start");
      await delay(100);
    }
    browser = await chromium.launch({ channel: process.env.PLAYWRIGHT_CHANNEL ?? "chrome" });
    const page = await browser.newPage({ viewport });
    page.setDefaultTimeout(8000);
    await verify({ page, origin, apiOrigin });
  } finally {
    await browser?.close();
    if (backend.exitCode === null) {
      const exited = once(backend, "exit");
      backend.kill();
      await Promise.race([exited, delay(2000)]);
    }
    await vite.close();
  }
}
