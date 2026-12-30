import { defineConfig, devices } from "@playwright/test";

const PORT = 8100;

export default defineConfig({
  testDir: "tests",
  // The only name that `check` protects.
  testMatch: "**/*.spec.ts",
  forbidOnly: true,
  fullyParallel: true,
  // A field with another name would make every test wait until its limit.
  maxFailures: 1,
  reporter: "line",
  use: { baseURL: `http://localhost:${PORT}`, locale: "es-ES" },
  projects: [
    { name: "chromium", use: devices["Desktop Chrome"] },
    { name: "webkit", use: devices["Desktop Safari"] },
  ],
  // The real application, which serves the web already built.
  webServer: {
    command: `uv run --locked uvicorn plant.api:app --no-access-log --port ${PORT}`,
    cwd: "..",
    // No screen asks for data yet, so it does not matter that nobody answers here.
    env: { DATABASE_URL: "postgresql://nobody@localhost:1/none" },
    url: `http://localhost:${PORT}`,
    reuseExistingServer: false,
  },
});
