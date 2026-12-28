import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

// Tiny, in-memory text PDF. All content is ASCII, so offsets are in bytes.
function voiceResume(email: string) {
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
  return { name: "voice.pdf", mimeType: "application/pdf", buffer: Buffer.from(pdf, "ascii") };
}

test("candidate checks an audio response and receives local feedback", async ({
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

  const email = "voice-" + randomUUID().slice(0, 10) + "@example.test";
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
    multipart: { file: voiceResume(email) },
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
  await page.locator('[data-page="voice"]:visible').first().click();
  await page.getByRole("button", { name: "New voice answer" }).click();
  await dialog
    .getByRole("combobox", { name: "Profile", exact: true })
    .selectOption(String(profile.candidate_id));
  const submit = dialog.getByRole("button", { name: "Save for human review" });
  await expect(submit).toBeDisabled();
  await dialog.getByRole("checkbox", { name: /I agree to save/ }).check();
  // The silent WAV exercises playback and persistence without recording a real person.
  const wav = Buffer.alloc(8044);
  wav.write("RIFF", 0);
  wav.writeUInt32LE(wav.length - 8, 4);
  wav.write("WAVEfmt ", 8);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20);
  wav.writeUInt16LE(1, 22);
  wav.writeUInt32LE(8000, 24);
  wav.writeUInt32LE(16000, 28);
  wav.writeUInt16LE(2, 32);
  wav.writeUInt16LE(16, 34);
  wav.write("data", 36);
  wav.writeUInt32LE(8000, 40);
  await dialog
    .locator('input[type="file"]')
    .setInputFiles({ name: "answer.wav", mimeType: "audio/wav", buffer: wav });
  await expect(dialog.locator("audio")).toBeVisible();
  const answer =
    "I built a Python data pipeline and tested duplicate records with pytest. I chose a dictionary because it removed duplicate IDs. My checks reduced failures from twelve to zero.";
  await dialog.getByLabel("Review transcript").fill(answer);
  await dialog.getByLabel(/Your confidence/).selectOption("4");
  await dialog.getByRole("checkbox", { name: /local AI feedback/ }).check();
  const created = page.waitForResponse(
    (r) => r.url() === api + "/api/voice/answers" && r.request().method() === "POST",
  );
  const checked = page.waitForResponse(
    (r) => r.url().endsWith("/evaluate") && r.request().method() === "POST",
    { timeout: 110000 },
  );
  await dialog.getByRole("button", { name: "Save and get feedback" }).click();
  expect((await created).status()).toBe(201);
  const checkedResponse = await checked;
  expect(checkedResponse.status()).toBe(200);
  const result = await checkedResponse.json();
  expect(result.mode).toBe("local");
  expect(result.overall).toBeGreaterThanOrEqual(0);
  expect(result.overall).toBeLessThanOrEqual(100);
  await expect(dialog).not.toBeVisible();
  await expect(page.locator(".vc-assessment")).toContainText(result.feedback);
  await expect(page.locator(".vc-page")).toContainText("4/5");
  await page.getByRole("button", { name: "Load recording" }).click();
  await expect(page.locator(".vc-page audio")).toBeVisible();
  await page.reload();
  await expect(page.locator(".vc-assessment")).toContainText(result.feedback);
  await page.screenshot({ path: info.outputPath("voice-feedback.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(390);
});
