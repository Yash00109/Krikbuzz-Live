import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { test } from "node:test";
import { withBrowser } from "./support.mjs";

test("mobile signup, sign out, login error and successful login via PostgreSQL", {
  skip: !process.env.TEST_DATABASE_URL,
  timeout: 45000,
}, async () => {
  await withBrowser(async ({ page, origin }) => {
    const email = `browser-${randomUUID()}@example.com`;
    await page.goto(origin);
    await page.getByRole("button", { name: "Create a fan account" }).click();
    await page.getByLabel("Name").fill("Browser Fan");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password").fill("local-browser-password");
    await page.getByRole("button", { name: "Create account", exact: true }).click();
    await page.getByRole("heading", { name: "Signed in" }).waitFor();
    assert.equal(await page.getByText("Browser Fan").textContent(), "Browser Fan");
    assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password").fill("wrong-password");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.getByRole("alert").waitFor();
    assert.match(await page.getByRole("alert").textContent(), /Invalid email or password/);
    await page.getByLabel("Password").fill("local-browser-password");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.getByRole("heading", { name: "Signed in" }).waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
  });
});
