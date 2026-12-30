import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "tests",
  // The only name that `check` protects.
  testMatch: "**/*.spec.ts",
  forbidOnly: true,
  fullyParallel: true,
  // The same in every computer: all the cores of GitHub, less than half of a Mac.
  workers: 4,
  // A field with another name would make every test wait until its limit.
  maxFailures: 1,
  reporter: "line",
  // The address is the one of the server that `tests/plant.ts` starts.
  use: { locale: "es-ES" },
  projects: [
    { name: "chromium", use: devices["Desktop Chrome"] },
    { name: "webkit", use: devices["Desktop Safari"] },
  ],
});
