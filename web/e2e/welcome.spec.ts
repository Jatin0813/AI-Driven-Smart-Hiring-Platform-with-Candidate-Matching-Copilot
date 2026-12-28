import { expect, test } from "@playwright/test";

test("the web server exposes only public assets and the API port and demo flag", async ({
  request,
  baseURL,
}) => {
  if (baseURL !== "http://127.0.0.1:8728" || !process.env.RC_TEST_INVITE)
    throw new Error("Start the isolated website test runner.");
  const config = await request.get("/runtime-config.json");
  expect(await config.json()).toEqual({ apiPort: 8128, demo: false });
  expect(config.headers()["cache-control"]).toBe("no-store");
  for (const path of ["/.env", "/recruitment_copilot.db", "/app/main.py", "/api.ts"]) {
    expect((await request.get(path)).status()).toBe(404);
  }
});

test("role gallery, keyboard access, responsive layout and sign-in options", async ({
  page,
  baseURL,
}, info) => {
  if (!baseURL || !process.env.RC_TEST_INVITE)
    throw new Error("Start the isolated website test runner.");
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await expect(page.getByText("within reach.")).toBeVisible();
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(600);
  await page.screenshot({ path: info.outputPath("landing.png") });
  await page.getByRole("button", { name: "Recruiters", exact: true }).click();
  await expect(page.getByText("behind the resume.")).toBeVisible();
  await page.getByRole("button", { name: "Moderators", exact: true }).click();
  await page.locator(".role-card").last().click();
  await expect(page.getByRole("dialog").getByRole("button", { name: "Moderator" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Explore features" }).click();
  await page.locator(".gallery-choices button").last().click();
  await expect(page.getByText("Evidence for a human review.")).toBeVisible();
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const width of [390, 320, 768, 1024]) {
    await page.setViewportSize({ width, height: 850 });
    await page.getByRole("button", { name: "Candidates", exact: true }).click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
      .toBeLessThanOrEqual(width);
    if (width === 390) {
      await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
      await page.waitForTimeout(600);
      await page.screenshot({ path: info.outputPath("mobile.png") });
    }
    await page.getByRole("button", { name: "Sign in", exact: true }).first().click();
    await expect(page.getByRole("dialog")).toBeVisible();
    if (width === 390) await page.screenshot({ path: info.outputPath("dialog.png") });
    await page.keyboard.press("Escape");
  }
  expect(errors).toEqual([]);
});
