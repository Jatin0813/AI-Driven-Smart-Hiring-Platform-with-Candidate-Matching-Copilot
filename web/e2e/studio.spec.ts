import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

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
    throw Error("Studio automation requires dedicated loopback test ports.");
  }
  return u;
}

test("recruiter creates a local AI interview, records an answer and downloads its report", async ({
  page,
  request,
  baseURL,
}) => {
  test.setTimeout(310_000);
  const api = isolatedOrigin(process.env.RC_TEST_API);
  const ui = isolatedOrigin(baseURL);
  if (!process.env.RC_TEST_INVITE || api.port === ui.port)
    throw Error("Set RC_TEST_INVITE and separate UI and API test ports.");
  const config = await request.get(ui.origin + "/runtime-config.json", { maxRedirects: 0 });
  expect(config.ok()).toBeTruthy();
  expect((await config.json()).apiPort).toBe(Number(api.port));
  const suffix = randomUUID().slice(0, 10);
  const email = "studio-staff-" + suffix + "@example.test";
  const password = "Test-" + randomUUID();
  const signup = await request.post(api.origin + "/api/auth/register", {
    maxRedirects: 0,
    data: {
      role: "recruiter",
      email,
      password,
      full_name: "Synthetic Recruiter",
      organization: "Example Studio",
    },
  });
  expect(signup.status()).toBe(201);
  const account = await signup.json();
  // Never exercise a cloud model or send external ATS data from this test.
  expect(account.user.studio_evaluation_mode).toBe("local");
  expect(account.user.studio_mode).toBe("demo");

  await page.goto("/");
  await page.getByRole("button", { name: "Sign in", exact: true }).first().click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Recruiter" }).click();
  await dialog.getByLabel("Email address").fill(email);
  await dialog.locator('input[name="password"]').fill(password);
  await dialog.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(dialog).not.toBeVisible();
  await page.locator('[data-page="studio"]:visible').first().click();

  const studio = page.locator(".studio-wrap");
  await expect(studio.getByText("Local AI", { exact: true }).first()).toBeVisible();
  await studio.getByRole("button", { name: "Add candidate", exact: true }).click();
  const name = "Casey Example " + suffix;
  await dialog.getByLabel("Full name").fill(name);
  await dialog.getByLabel("Candidate email").fill("studio-person-" + suffix + "@example.test");
  await dialog.getByLabel("Target role").fill("Python developer");
  await dialog.getByRole("button", { name: "Create candidate" }).click();
  await expect(dialog).not.toBeVisible();
  await expect(studio.getByRole("heading", { name, exact: true })).toBeVisible();
  await studio.getByRole("button", { name: "Assign an interview" }).click();
  await expect(dialog.getByLabel("Application")).toHaveValue("");
  const nextPost = (route: string) =>
    page.waitForResponse(
      (response) =>
        response.url() === "http://127.0.0.1:" + api.port + route &&
        response.request().method() === "POST",
      { timeout: 140_000 },
    );
  const started = nextPost("/start-interview");
  await dialog.getByRole("button", { name: "Start interview" }).click();
  const assigned = await started;
  expect(assigned.status()).toBe(201);
  const session = await assigned.json();
  expect(session.evaluation_mode).toBe("local");
  expect(session.total_questions, "Start isolated API with STUDIO_QUESTION_COUNT=1").toBe(1);
  expect(session.ats_application_id).toBeNull();
  await expect(dialog).not.toBeVisible();
  await studio.getByRole("button", { name: "Record answers" }).click();
  await expect(studio.getByText("Question 1 of 1", { exact: true })).toBeVisible();
  const answer =
    "I reproduced the problem with pytest and an empty list. I added an early return and ran 38 tests to verify the fix.";
  await studio.getByLabel("Candidate answer").fill(answer);
  const submitted = nextPost("/submit-answer");
  await studio.getByRole("button", { name: "Finish interview" }).click();
  const result = await submitted;
  expect(result.ok()).toBeTruthy();
  const acknowledgement = await result.json();
  expect(acknowledgement.completed, acknowledgement.message).toBe(true);
  expect(acknowledgement.score).toBeGreaterThanOrEqual(0);
  expect(acknowledgement.score).toBeLessThanOrEqual(10);
  await expect(studio.getByRole("heading", { name: "Interview complete" })).toBeVisible();

  await studio.getByRole("button", { name: "Read report" }).click();
  await expect(studio.getByText(answer, { exact: true })).toBeVisible();
  await expect(studio.getByText("No external application is linked to this report.")).toBeVisible();
  const fileReady = page.waitForEvent("download");
  await studio.getByRole("button", { name: "Download PDF" }).click();
  const pdf = await fileReady;
  expect(pdf.suggestedFilename()).toBe("interview-" + acknowledgement.report_id + ".pdf");
  expect((await readFile(await pdf.path())).subarray(0, 4).toString()).toBe("%PDF");

  const note = "Review the test coverage with the technical lead.";
  await studio.getByLabel("Review note").fill(note);
  await studio.getByRole("button", { name: "Save human review" }).click();
  await expect(studio.getByText(note, { exact: true })).toBeVisible();
  const exports = await request.get(api.origin + "/api/studio/exports", {
    headers: { Authorization: "Bearer " + account.access_token },
    maxRedirects: 0,
  });
  expect(exports.ok()).toBeTruthy();
  expect(await exports.json()).toEqual([]);
});
