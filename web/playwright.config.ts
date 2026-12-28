import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  reporter: "list",
  timeout: 65000,
  expect: { timeout: 10000 },
  use: {
    baseURL: process.env.RC_TEST_UI,
    channel: process.env.RC_BROWSER || "msedge",
    headless: true,
    viewport: { width: 1440, height: 920 },
    actionTimeout: 14000,
    screenshot: "only-on-failure",
  },
});
