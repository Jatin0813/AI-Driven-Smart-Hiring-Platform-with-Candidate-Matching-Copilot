import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";

test("sign up, sign out and sign back in without WebGL", async ({ page, baseURL, request }) => {
  if (baseURL !== "http://127.0.0.1:8728" || !process.env.RC_TEST_INVITE)
    throw Error("Use scripts.test_website with disposable records.");
  expect((await (await request.get(baseURL + "/runtime-config.json")).json()).apiPort).toBe(8128);
  const email = randomUUID() + "@example.test";
  const password = "Test-" + randomUUID();
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.addInitScript(() => {
    const getContext = HTMLCanvasElement.prototype.getContext;
    Object.defineProperty(HTMLCanvasElement.prototype, "getContext", {
      value: function (type: string, ...args: unknown[]) {
        return type.startsWith("webgl") ? null : Reflect.apply(getContext, this, [type, ...args]);
      },
    });
  });
  await page.goto("/");
  await expect(page.locator(".three-backdrop canvas")).toBeAttached();
  await expect(page.locator(".wave-fallback")).toBeVisible();
  await page.getByRole("button", { name: "Create account", exact: true }).first().click();
  const dialog = page.getByRole("dialog");
  await dialog.locator('input[name="full_name"]').fill("Alex Miller");
  await dialog.getByLabel("Email address").fill(email);
  await dialog.locator('input[name="password"]').fill(password);
  await dialog.getByRole("button", { name: "Create account", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Welcome, Alex" })).toBeVisible();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await page.getByRole("button", { name: "Sign in", exact: true }).first().click();
  await dialog.getByLabel("Email address").fill(email);
  await dialog.locator('input[name="password"]').fill(password);
  await dialog.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Welcome, Alex" })).toBeVisible();
  expect(errors).toEqual([]);
});
