import { defineConfig, devices } from "@playwright/test";

/**
 * Goes through the demo of an app that's running somewhere, like a visitor. For the one on your
 * computer: WEB_URL=http://localhost:3000 API_URL=http://127.0.0.1:8000 pnpm e2e
 */
const chrome = process.env.CHROME_PATH;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  // One address can open ten copies of the demo an hour, so there's no room for many tries.
  retries: process.env.CI ? 1 : 0,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  reporter: process.env.CI ? [["github"], ["list"], ["html", { open: "never" }]] : [["list"]],
  use: {
    ...devices["Desktop Chrome"],
    viewport: { width: 1440, height: 900 },
    baseURL: process.env.WEB_URL ?? "https://careerpilot-web-chi.vercel.app",
    actionTimeout: 15_000,
    navigationTimeout: 30_000,
    trace: "on-first-retry",
    screenshot: "only-on-failure",
    // The Chrome that's installed, so there's nothing to download first.
    ...(chrome ? { launchOptions: { executablePath: chrome } } : { channel: "chrome" }),
  },
});
