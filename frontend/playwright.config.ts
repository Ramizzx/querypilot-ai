import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.QP_E2E_URL || "http://127.0.0.1:3000";
const browserPath = process.env.QP_CHROME_PATH;

export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 25_000 },
  reporter: "list",
  use: {
    ...devices["Desktop Chrome"], baseURL, headless: true, trace: "retain-on-failure", navigationTimeout: 60_000,
    launchOptions: browserPath ? { executablePath: browserPath } : undefined,
  },
  webServer: process.env.QP_E2E_URL ? undefined : {
    command: "npm run dev", url: baseURL, reuseExistingServer: !process.env.CI,
  },
});
