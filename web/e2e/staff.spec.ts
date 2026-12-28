import { randomUUID } from "node:crypto";
import { expect, test, type Page } from "@playwright/test";

function isolatedOrigin(raw?: string) {
  if (!raw) throw Error("A local test address is required.");
  const u = new URL(raw);
  if (
    u.protocol !== "http:" ||
    !["127.0.0.1", "localhost"].includes(u.hostname) ||
    !u.port ||
    ["8000", "8013", "8501", "8513"].includes(u.port) ||
    u.username ||
    u.password ||
    u.pathname !== "/" ||
    u.search ||
    u.hash
  ) {
    throw Error("Staff automation requires dedicated loopback test ports.");
  }
  return u;
}

test("a recruiter posts a job and a moderator reviews, cancels deletion and confirms removal", async ({
  page,
  request,
  baseURL,
}) => {
  test.setTimeout(120_000);
  const api = isolatedOrigin(process.env.RC_TEST_API);
  const ui = isolatedOrigin(baseURL);
  const invite = process.env.RC_TEST_INVITE;
  if (!invite || api.port === ui.port)
    throw Error("Set RC_TEST_INVITE and separate UI and API test ports.");
  const config = await request.get(ui.origin + "/runtime-config.json", { maxRedirects: 0 });
  expect(config.ok()).toBeTruthy();
  expect((await config.json()).apiPort).toBe(Number(api.port));

  const key = randomUUID();
  const email = (role: string) => role + "-" + key + "@example.test";
  const password = "Test-" + randomUUID();
  async function register(role: string) {
    const res = await request.post(api.origin + "/api/auth/register", {
      maxRedirects: 0,
      data: {
        role,
        full_name: "Sample Staff",
        organization: "Test Company",
        email: email(role),
        password,
        invite_code: role === "hr_manager" ? invite : "",
      },
    });
    expect(res.status()).toBe(201);
    const token = (await res.json()).access_token;
    expect(typeof token).toBe("string");
    return token as string;
  }
  async function login(target: Page, role: "recruiter" | "hr_manager") {
    await target.goto(ui.origin);
    await target.getByRole("button", { name: "Sign in", exact: true }).first().click();
    const dialog = target.getByRole("dialog");
    await dialog
      .getByRole("button", { name: role === "recruiter" ? "Recruiter" : "Moderator", exact: true })
      .click();
    await dialog.getByLabel("Email address").fill(email(role));
    await dialog.locator('input[name="password"]').fill(password);
    await dialog.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(dialog).not.toBeVisible();
  }
  await register("recruiter");
  await register("hr_manager");
  const viewer = await register("candidate");
  const title = "Integration QA " + key.slice(0, 10);
  const host = api.origin.replace("localhost", "127.0.0.1");
  await login(page, "recruiter");
  await page.locator('[data-page="jobs"]:visible').first().click();
  await page.locator(".sf-root").getByRole("button", { name: "Post a job" }).click();
  const form = page.getByRole("dialog", { name: "Post a job" });
  await form.getByLabel("Job title").fill(title);
  await form.getByLabel("Location").fill("Remote");
  await form
    .getByLabel("Description")
    .fill("Build web interfaces, write automated tests and investigate service failures.");
  await form.getByLabel("Required skills").fill("SQL, Python");
  const submitted = page.waitForResponse(
    (r) => r.url() === host + "/api/jobs" && r.request().method() === "POST",
  );
  await form.getByRole("button", { name: "Submit for approval" }).click();
  const result = await submitted;
  expect(result.status()).toBe(201);
  const job = await result.json();
  expect(job).toMatchObject({ status: "pending_review", title });
  expect(job.job_id).toBeGreaterThan(0);
  const visible = async () => {
    const r = await request.get(api.origin + "/api/jobs", {
      maxRedirects: 0,
      headers: { Authorization: "Bearer " + viewer },
    });
    expect(r.ok()).toBeTruthy();
    return (await r.json()).some((j: { job_id: number }) => j.job_id === job.job_id);
  };
  await expect(page.getByRole("article").filter({ hasText: title })).toContainText("Pending review");
  expect(await visible()).toBe(false);

  const moderator = await page.context().newPage();
  await login(moderator, "hr_manager");
  await moderator.locator('[data-page="approvals"]:visible').first().click();
  const desk = moderator.locator(".sf-root");
  await desk.getByRole("button").filter({ hasText: title }).click();
  await expect(desk.getByRole("heading", { name: title })).toBeVisible();
  await expect(desk.getByText("Posting #" + job.job_id, { exact: false })).toBeVisible();
  await desk.getByLabel("Review notes").fill("Job requirements and location verified.");
  const reviewed = moderator.waitForResponse(
    (r) => r.url().startsWith(host + "/api/approvals/") && r.request().method() === "POST",
  );
  await desk.getByRole("button", { name: "Approve & publish" }).click();
  const decision = await reviewed;
  expect(await decision.json()).toMatchObject({ entity_id: job.job_id, decision: "approved" });
  expect(await visible()).toBe(true);
  await moderator.locator('[data-page="jobs"]:visible').first().click();
  const card = desk.getByRole("article").filter({ hasText: title });
  await expect(card).toContainText("Active");
  await card.getByRole("button", { name: "Delete posting", exact: true }).click();
  const confirm = moderator.getByRole("dialog");
  await expect(confirm).toContainText(title + " · #" + job.job_id);
  await confirm.getByRole("button", { name: "Cancel" }).click();
  await expect(confirm.getByRole("button", { name: "Confirm deletion" })).not.toBeVisible();
  expect(await visible()).toBe(true);
  await confirm.getByRole("button", { name: "Delete posting", exact: true }).click();
  await expect(confirm).toContainText(title + " · #" + job.job_id);
  const deleted = moderator.waitForResponse(
    (r) => r.url() === host + "/api/jobs/" + job.job_id && r.request().method() === "DELETE",
  );
  await confirm.getByRole("button", { name: "Confirm deletion" }).click();
  expect((await deleted).status()).toBe(200);
  await expect(confirm).not.toBeVisible();
  await expect(card).toHaveCount(0);
  expect(await visible()).toBe(false);
  await moderator.close();
});
