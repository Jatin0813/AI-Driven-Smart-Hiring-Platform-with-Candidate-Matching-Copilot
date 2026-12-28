import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

// Tiny, in-memory text PDF. All content is ASCII, so offsets are in bytes.
function sampleResume(email: string, skills: string) {
  const lines = [
    "Taylor Example",
    email,
    "Skills",
    skills,
    "Experience",
    "Two years testing Python APIs",
    "Education",
    "Example College, Computer Science",
  ];
  const stream =
    "BT /F1 12 Tf 40 750 Td 18 TL\n" + lines.map((line) => "(" + line + ") Tj T*").join("\n") + "\nET\n";
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    "<< /Length " + stream.length + " >>\nstream\n" + stream + "endstream",
  ];
  let pdf = "%PDF-1.4\n";
  const offsets = ["0000000000 65535 f "];
  objects.forEach((obj, i) => {
    offsets.push(String(pdf.length).padStart(10, "0") + " 00000 n ");
    pdf += i + 1 + " 0 obj\n" + obj + "\nendobj\n";
  });
  pdf +=
    "xref\n0 6\n" +
    offsets.join("\n") +
    "\ntrailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n" +
    pdf.length +
    "\n%%EOF\n";
  return { name: "practice.pdf", mimeType: "application/pdf", buffer: Buffer.from(pdf, "ascii") };
}

test("course recommendations and checked exercises stay with the selected profile and job", async ({
  page,
  request,
  baseURL,
}, info) => {
  const api = "http://127.0.0.1:8128";
  const invite = process.env.RC_TEST_INVITE;
  if (!invite || baseURL !== "http://127.0.0.1:8728" || api !== process.env.RC_TEST_API)
    throw Error("Use the isolated scripts.test_website runner.");
  expect(
    (await (await request.get(baseURL + "/runtime-config.json", { maxRedirects: 0 })).json()).apiPort,
  ).toBe(8128);
  const suffix = randomUUID().slice(0, 8);
  async function post(path: string, data: object, token?: string) {
    const r = await request.post(api + "/api/" + path, {
      data,
      maxRedirects: 0,
      headers: token ? { Authorization: "Bearer " + token } : {},
    });
    expect(r.ok(), path).toBeTruthy();
    return r.json();
  }
  async function signup(role: string) {
    const r = await post("auth/register", {
      role,
      email: role + suffix + "@example.test",
      full_name: "Reese Morgan",
      password: "Learn-" + randomUUID(),
      invite_code: role === "hr_manager" ? invite : "",
    });
    return r.access_token;
  }
  const token = await signup("candidate");
  const staff = await signup("recruiter");
  const mod = await signup("hr_manager");
  async function profile(skills: string) {
    const upload = await request.post(api + "/api/upload_resume", {
      headers: { Authorization: "Bearer " + token },
      maxRedirects: 0,
      multipart: { file: sampleResume("candidate" + suffix + "@example.test", skills) },
    });
    expect(upload.status()).toBe(201);
    return (await upload.json()).candidate_id;
  }
  const first = await profile("Python, SQL");
  const second = await profile("Python, Docker");
  const title = "Platform engineer " + suffix;
  const job = await post(
    "jobs",
    {
      title,
      company: "Sample Works",
      description: "Package and support a reporting service for internal teams.",
      required_skills: ["Python", "SQL", "Docker"],
      preferred_skills: ["Kubernetes", "Communication"],
    },
    staff,
  );
  const approvals = await request.get(api + "/api/approvals", {
    headers: { Authorization: "Bearer " + mod },
    maxRedirects: 0,
  });
  const approval = (await approvals.json()).find(
    (a: { entity_type: string; entity_id: number }) =>
      a.entity_type === "job" && a.entity_id === job.job_id,
  );
  await post("approvals/" + approval.approval_id + "/review", { decision: "approved" }, mod);
  await page.goto("/");
  await page.evaluate((t) => sessionStorage.setItem("rc.account", t), token);
  await page.reload();
  await page.locator('[data-page="jobs"]').click();
  await page.getByRole("combobox", { name: /Applying with/ }).selectOption(String(first));
  const card = page.getByRole("article").filter({ hasText: title });
  await card.getByRole("button", { name: "Review & apply" }).click();
  const modal = page.getByRole("dialog");
  await modal.locator(".lp-preview summary").click();
  await expect(modal.locator(".lp-course").first()).toHaveAttribute(
    "href",
    /^https:\/\/docs\.docker\.com\//,
  );
  await modal.getByRole("combobox", { name: /Where did you find/ }).selectOption("Referral");
  const submitted = page.waitForResponse(
    (r) => r.request().method() === "POST" && r.url() === api + "/api/applications",
  );
  await modal.getByRole("button", { name: /Submit application/ }).click();
  expect((await (await submitted).json()).source).toBe("Referral");
  await expect(modal).not.toBeVisible();
  await card.getByRole("button", { name: "Skill gaps & courses" }).click();
  const plan = page.locator(".lp-page");
  const picker = plan.getByRole("combobox", { name: /Resume profile/ });
  await expect(picker).toHaveValue(String(first));
  await expect(plan.getByRole("combobox", { name: /Target job/ })).toHaveValue(String(job.job_id));
  const firstLesson = plan.locator(".lp-lesson").first();
  await expect(firstLesson.getByRole("heading")).toHaveText("Docker");
  await firstLesson.getByRole("button", { name: "Mark exercise complete" }).click();
  await page.screenshot({ path: info.outputPath("learning.png"), animations: "disabled" });
  await picker.selectOption(String(second));
  await expect(firstLesson.getByRole("heading")).toHaveText("SQL");
  await expect(plan.getByText("0 / 3", { exact: true })).toBeVisible();
  await picker.selectOption(String(first));
  await expect(firstLesson.getByRole("button", { name: "Exercise completed" })).toBeVisible();
  await page.setViewportSize({ width: 375, height: 830 });
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(375);
  await plan.getByRole("button", { name: "Preferred", exact: true }).click();
  await expect(plan.locator(".lp-lesson")).toHaveCount(2);
  await page.screenshot({
    path: info.outputPath("learning-mobile.png"),
    animations: "disabled",
    fullPage: true,
  });
});
