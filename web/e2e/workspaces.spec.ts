import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";

for (const role of ["candidate", "recruiter", "hr_manager"]) {
  test("Workspace navigation for " + role, async ({ page, baseURL, request }, info) => {
    const api = process.env.RC_TEST_API;
    const invite = process.env.RC_TEST_INVITE;
    if (baseURL !== "http://127.0.0.1:8728" || api !== "http://127.0.0.1:8128" || !invite)
      throw Error("Use scripts.test_website with disposable records.");
    expect((await (await request.get(baseURL + "/runtime-config.json")).json()).apiPort).toBe(8128);
    const res = await request.post(api + "/api/auth/register", {
      maxRedirects: 0,
      data: {
        role,
        email: randomUUID() + "@example.test",
        full_name: "Maya Shah",
        password: "Test-" + randomUUID(),
        organization: "Example Company",
        invite_code: role === "hr_manager" ? invite : "",
      },
    });
    expect(res.status()).toBe(201);
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("response", (r) => {
      if (r.status() >= 400) errors.push(r.status() + " " + r.url());
    });
    await page.goto("/");
    await page.evaluate((t) => sessionStorage.setItem("rc.account", t), (await res.json()).access_token);
    const started = Date.now();
    await page.reload();
    await expect(page.locator(".workspace")).toBeVisible();
    await expect(page.locator(".dash .stat")).toHaveCount(4);
    await expect(page.locator("main .rc-loader")).toHaveCount(0);
    const elapsed = Date.now()-started;
    console.log("DASHBOARD_MS " + role + " " + elapsed);
    await page.keyboard.press("Control+k");
    const search = page.getByRole("dialog");
    await expect(search).toBeVisible();
    await search.getByRole("textbox").fill("dashboard");
    await search.getByRole("textbox").press("Enter");
    await expect(search).not.toBeVisible();
    await page.getByRole("button", { name: "Notifications", exact: true }).click();
    await expect(page.locator(".notifications")).toBeVisible();
    await page.keyboard.press("Escape");
    const pages = await page
      .locator("nav [data-page]")
      .evaluateAll((ns) => ns.map((n) => n.getAttribute("data-page")!));
    expect(pages.length).toBeGreaterThanOrEqual(6);
    for (const name of pages) {
      await page.setViewportSize({ width: 1376, height: 866 });
      await page.locator('[data-page="' + name + '"]').click();
      await page.waitForLoadState("networkidle");
      await expect(page.locator("main .rc-loader")).toHaveCount(0);
      await expect(page.locator("main .error")).toHaveCount(0);
      if (name === "dashboard") await page.waitForTimeout(700);
      if (["dashboard", "studio", "profile", "analytics", "voice"].includes(name))
        await page.screenshot({ path: info.outputPath(role + "-" + name + ".png") });
      await page.setViewportSize({ width: 375, height: 840 });
      await expect
        .poll(() => page.evaluate(() => document.documentElement.scrollWidth), {
          message: role + " " + name + " width",
          timeout: 2200,
        })
        .toBeLessThanOrEqual(375);
      if (name === "dashboard") await page.waitForTimeout(400);
      if (name === "dashboard") await page.screenshot({ path: info.outputPath(role + "-phone.png") });
    }
    await page.getByRole("button", { name: "Dark mode" }).click();
    await page.reload();
    await expect(page.locator(".workspace")).toHaveAttribute("data-theme", "dark");
    await page.getByRole("button", { name: "Toggle navigation" }).click();
    await page.locator('[data-page="dashboard"]').click();
    await page.waitForLoadState("networkidle");
    await page.screenshot({ path: info.outputPath(role + "-dark.png") });
    await page.getByRole("button", { name: "Toggle navigation" }).click();
    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(page.locator(".welcome")).toBeVisible();
    expect(await page.evaluate(() => sessionStorage.getItem("rc.account"))).toBeNull();
    expect(errors).toEqual([]);
  });
}
