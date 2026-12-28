import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

// Generate a real, selectable-text PDF in memory. The fixture contains only ASCII
// so byte offsets and text lengths agree, including the PDF cross-reference table.
function resume(name: string, email: string) {
  const lines = [
    name,
    email,
    "Skills",
    "Python, SQL, Django",
    "Education",
    "Bachelor of Computer Science, Example University, 2025",
    "Experience",
    "Two years creating web applications and testing REST services.",
  ];
  const stream =
    "BT /F1 12 Tf 40 750 Td 20 TL\n" + lines.map((line) => "(" + line + ") Tj T*").join("\n") + "\nET\n";
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    "<< /Length " + stream.length + " >>\nstream\n" + stream + "endstream",
  ];
  let pdf = "%PDF-1.4\n";
  const xref = ["0000000000 65535 f "];
  objects.forEach((obj, i) => {
    xref.push(String(pdf.length).padStart(10, "0") + " 00000 n ");
    pdf += i + 1 + " 0 obj\n" + obj + "\nendobj\n";
  });
  const offset = pdf.length;
  pdf +=
    "xref\n0 6\n" +
    xref.join("\n") +
    "\ntrailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n" +
    offset +
    "\n%%EOF\n";
  return { name: "sample-resume.pdf", mimeType: "application/pdf", buffer: Buffer.from(pdf, "ascii") };
}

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
    throw Error("Candidate automation requires dedicated loopback test ports.");
  }
  return u;
}

test("candidate saves two resumes and applies with the earlier edited profile", async ({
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

  const suffix = randomUUID().slice(0, 10);
  const password = "Test-" + randomUUID();
  async function post(route: string, data: object, token?: string) {
    const r = await request.post(api.origin + route, {
      data,
      maxRedirects: 0,
      headers: token ? { Authorization: "Bearer " + token } : {},
    });
    expect(r.ok(), route + " status " + r.status()).toBeTruthy();
    return r.json();
  }
  async function get(route: string, token: string) {
    const r = await request.get(api.origin + route, {
      maxRedirects: 0,
      headers: { Authorization: "Bearer " + token },
    });
    expect(r.ok(), route + " status " + r.status()).toBeTruthy();
    return r.json();
  }
  const email = "candidate-" + suffix + "@example.test";
  async function register(role: string) {
    const user = await post("/api/auth/register", {
      full_name: "Sample User",
      role,
      password,
      email: role + "-" + suffix + "@example.test",
      invite_code: role === "hr_manager" ? invite : "",
    });
    expect(typeof user.access_token).toBe("string");
    return user.access_token as string;
  }
  const moderator = await register("hr_manager");
  const recruiter = await register("recruiter");
  const candidate = await register("candidate");
  const title = "Test Developer " + suffix;
  const job = await post(
    "/api/jobs",
    {
      title,
      company: "Sample Labs",
      location: "Remote",
      description: "Use Python and SQL to build and test web applications for our team.",
      required_skills: ["Python", "SQL"],
    },
    recruiter,
  );
  expect(
    (await get("/api/jobs", candidate)).some((j: { job_id: number }) => j.job_id === job.job_id),
  ).toBe(false);
  const approval = (await get("/api/approvals", moderator)).find(
    (a: { entity_id: number; entity_type: string }) =>
      a.entity_type === "job" && a.entity_id === job.job_id,
  );
  expect(approval).toBeDefined();
  await post("/api/approvals/" + approval.approval_id + "/review", { decision: "approved" }, moderator);

  await page.goto("/");
  await page.getByRole("button", { name: "Sign in", exact: true }).first().click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Email address").fill(email);
  await dialog.locator('input[name="password"]').fill(password);
  await dialog.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(dialog).not.toBeVisible();
  await page
    .getByRole("button", { name: /Upload r[eé]sum[eé]/i })
    .first()
    .click();

  async function upload(name: string) {
    await dialog.locator("input[type=file]").setInputFiles(resume(name, email));
    const completed = page.waitForResponse(
      (r) =>
        r.url() === api.origin.replace("localhost", "127.0.0.1") + "/api/upload_resume" &&
        r.request().method() === "POST",
    );
    await dialog.getByRole("button", { name: "Extract and save profile" }).click();
    const response = await completed;
    expect(response.status()).toBe(201);
    await expect(dialog).not.toBeVisible();
    const result = await response.json();
    expect(result.email).toBe(email);
    return result.candidate_id as number;
  }
  const older = await upload("Jamie Taylor");
  await page.getByRole("button", { name: "Edit profile" }).click();
  await dialog.getByLabel("Full name").fill("Jamie Rivera");
  await dialog.getByRole("button", { name: "Save profile" }).click();
  await expect(dialog).not.toBeVisible();
  await expect(page.getByRole("heading", { name: "Jamie Rivera" })).toBeVisible();

  await page.locator(".cp-page").getByRole("button", { name: "Upload resume" }).first().click();
  const newer = await upload("Robin Taylor");
  expect(newer).not.toBe(older);
  await page.locator('[data-page="jobs"]:visible').first().click();
  const jobs = page.locator(".cp-page");
  await jobs.getByRole("searchbox").fill(suffix);
  const card = jobs.getByRole("article").filter({ hasText: title });
  await expect(card).toBeVisible();
  await card.getByRole("button", { name: "Bookmark " + title, exact: true }).click();
  await expect(card.getByRole("button", { name: "Remove bookmark for " + title })).toBeVisible();
  await jobs.getByRole("combobox", { name: /Applying with/ }).selectOption(String(older));
  await card.getByRole("button", { name: "Review & apply" }).click();
  await expect(dialog.getByRole("combobox", { name: /Application profile/ })).toHaveValue(String(older));
  await dialog.getByRole("button", { name: "Submit application · #" + older, exact: true }).click();
  await expect(dialog).not.toBeVisible();
  await expect(card.getByText("Applied", { exact: true })).toBeVisible();
  await jobs.getByRole("combobox", { name: /Applying with/ }).selectOption(String(newer));
  await expect(card.getByRole("button", { name: "Review & apply" })).toBeVisible();

  const applications = await get("/api/applications", candidate);
  expect(applications).toHaveLength(1);
  expect(applications[0]).toMatchObject({
    job_id: job.job_id,
    candidate_id: older,
    candidate_name: "Jamie Rivera",
  });
  await page.locator('[data-page="applications"]:visible').first().click();
  const application = page.getByRole("article").filter({ hasText: title });
  await expect(application.getByText("Jamie Rivera · #" + older)).toBeVisible();
  await expect(application.locator('[aria-current="step"]')).toHaveText("Applied");
});
