import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

// Tiny, in-memory text PDF. All content is ASCII, so offsets are in bytes.
function practiceResume(email: string) {
  const lines = [
    "Taylor Example",
    email,
    "Skills",
    "Python, SQL, Django",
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

test("candidate checks MCQs, revisits explanations after reload and saves a written answer", async ({
  page,
  request,
  baseURL,
}, info) => {
  test.setTimeout(120_000);
  const ui = "http://127.0.0.1:8728";
  const api = "http://127.0.0.1:8128";
  if (!process.env.RC_TEST_INVITE || baseURL !== ui || process.env.RC_TEST_API !== api) {
    throw Error("Use the disposable environment from scripts.test_website for practice tests.");
  }
  const config = await request.get(ui + "/runtime-config.json", { maxRedirects: 0 });
  expect(config.ok()).toBeTruthy();
  expect((await config.json()).apiPort).toBe(8128);

  const email = "practice-" + randomUUID().slice(0, 10) + "@example.test";
  const password = "Test-" + randomUUID();
  const signup = await request.post(api + "/api/auth/register", {
    maxRedirects: 0,
    data: { email, password, role: "candidate", full_name: "Taylor Example" },
  });
  expect(signup.status()).toBe(201);
  const account = await signup.json();
  expect(account.user.studio_mode).toBe("demo");
  const upload = await request.post(api + "/api/upload_resume", {
    maxRedirects: 0,
    headers: { Authorization: "Bearer " + account.access_token },
    multipart: { file: practiceResume(email) },
  });
  expect(upload.status()).toBe(201);
  const profile = await upload.json();
  expect(profile.email).toBe(email);

  await page.goto("/");
  await page.getByRole("button", { name: "Sign in", exact: true }).first().click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Email address").fill(email);
  await dialog.locator('input[name="password"]').fill(password);
  await dialog.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(dialog).not.toBeVisible();
  await page.locator('[data-page="practice"]:visible').first().click();

  const practice = page.locator(".cp-practice");
  const button = (name: string) => practice.getByRole("button", { name, exact: true });
  const slider = practice.getByRole("slider");
  const nextPost = (path: string) =>
    page.waitForResponse((r) => r.request().method() === "POST" && r.url() === api + "/api/" + path);
  async function generate() {
    await expect(slider).toHaveValue("5");
    await slider.press("Home");
    await expect(slider).toHaveValue("3");
    const created = nextPost("interview_questions");
    await button("Create 3 questions").click();
    const response = await created;
    expect(response.status()).toBe(201);
    const body = response.request().postDataJSON();
    expect(body.candidate_id).toBe(profile.candidate_id);
    expect(body.use_external_llm).toBeFalsy();
    const questions = await response.json();
    expect(questions).toHaveLength(3);
    return questions;
  }

  const written = button("Written answers");
  await expect(written).toBeVisible();
  await button("Multiple choice (MCQ)").click();
  const questions = await generate();
  const results: {
    question_id: number;
    answer: string;
    is_correct: boolean;
    correct_answer: string;
    explanation: string;
  }[] = [];
  let session: number | undefined;
  for (let i = 0; i < 3; i++) {
    const q = questions[i];
    expect(q.question_type).toBe("mcq");
    expect(q.options).toHaveLength(4);
    expect(new Set(q.options).size).toBe(4);
    for (const key of ["is_correct", "correct_answer", "explanation"]) expect(q).not.toHaveProperty(key);
    await expect(practice).toContainText(q.question);
    const choices = practice.locator('input[type="radio"]');
    await expect(choices).toHaveCount(4);
    await expect(choices.first()).toBeVisible();
    await expect(button("Check answer")).toBeDisabled();
    await choices.nth(i).check();
    await expect(choices.nth(i)).toBeChecked();
    await expect(button("Check answer")).toBeEnabled();
    if (i === 0) {
      const desktop = page.viewportSize()!;
      await page.screenshot({
        path: info.outputPath("quiz.png"),
        fullPage: true,
        animations: "disabled",
      });
      await page.setViewportSize({ width: 390, height: 844 });
      await page.screenshot({
        path: info.outputPath("quiz-mobile.png"),
        fullPage: true,
        animations: "disabled",
      });
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
      await page.setViewportSize(desktop);
    }
    const submitted = nextPost("interview_simulation");
    await button("Check answer").click();
    const response = await submitted;
    expect(response.status()).toBe(201);
    const body = response.request().postDataJSON();
    expect(body.question_id).toBe(q.question_id);
    expect(body.answer).toBe(q.options[i]);
    const grade = await response.json();
    session ??= grade.session_id;
    expect(grade.session_id).toBe(session);
    expect(grade.human_review_required).toBe(false);
    expect(grade.reviewer_score ?? null).toBeNull();
    expect(q.options).toContain(grade.correct_answer);
    expect(grade.is_correct).toBe(body.answer === grade.correct_answer);
    expect(grade.explanation).toEqual(expect.stringMatching(/\S/));
    await expect(practice).toContainText(grade.explanation);
    results.push({
      question_id: q.question_id,
      answer: body.answer,
      is_correct: grade.is_correct,
      correct_answer: grade.correct_answer,
      explanation: grade.explanation,
    });
    await button(i === 2 ? "See results" : "Next question").click();
  }

  await expect(practice.getByRole("heading", { name: "Practice complete" })).toBeVisible();
  async function checkReview() {
    await expect(dialog).toBeVisible();
    for (const result of results) {
      await expect(dialog).toContainText(result.answer);
      await expect(dialog).toContainText(result.explanation);
    }
    await expect(dialog).not.toContainText("Reviewer score");
    await dialog.getByRole("button", { name: "Close dialog" }).click();
    await expect(dialog).not.toBeVisible();
  }
  await button("Review answers").click();
  await checkReview();

  const savedList = page.waitForResponse(
    (r) => r.url() === api + "/api/interview/sessions" && r.request().method() === "GET",
  );
  await page.reload();
  const history = await (await savedList).json();
  expect(history).toMatchObject([
    {
      session_id: session,
      question_type: "mcq",
      answer_count: 3,
      correct_count: results.filter((r) => r.is_correct).length,
    },
  ]);
  const detail = page.waitForResponse(
    (r) => r.url() === api + "/api/interview/sessions/" + session && r.request().method() === "GET",
  );
  await page.locator(".cp-session").click();
  const saved = await (await detail).json();
  expect(saved.answers).toMatchObject(results.map((r) => ({ ...r, reviewer_score: null })));
  await checkReview();

  await expect(written).toBeVisible();
  const textSet = await generate();
  expect(textSet[0].question_type).toBe("written");
  await expect(practice.locator('input[type="radio"]')).toHaveCount(0);
  const save = button("Save and continue");
  await expect(save).toBeDisabled();
  await practice
    .locator("textarea")
    .fill("I tested a Python API with a small fixture and checked each response.");
  const answer = nextPost("interview_simulation");
  await save.click();
  const handoff = await (await answer).json();
  expect(handoff.human_review_required).toBe(true);
  expect(handoff.session_id).not.toBe(session);
  expect(handoff).not.toHaveProperty("is_correct");
  await expect(practice).toContainText(textSet[1].question);
});
