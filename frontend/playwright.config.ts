import { defineConfig } from "@playwright/test";

/** Needs the running stack (`./dev.ps1 up`). BASE_URL points at another address of the web app. */
export default defineConfig({
  testDir: "e2e",
  outputDir: "../artifacts/e2e",
  timeout: 300_000,
  expect: { timeout: 60_000 },
  workers: 2,
  fullyParallel: true,
  reporter: "list",
  use: {
    baseURL: process.env.BASE_URL ?? "http://127.0.0.1:5173",
    viewport: { width: 1440, height: 900 },
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
    actionTimeout: 20_000,
    // WebGL without a graphics card.
    launchOptions: { args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] },
  },
});
