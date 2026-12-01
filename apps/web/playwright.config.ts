import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

const repoRoot = path.resolve(import.meta.dirname, "../..");
const e2eSqlitePath = path.resolve(repoRoot, "apps/ai-engine/.e2e_osmosis.sqlite3");

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:3100",
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        channel: process.env.CI ? undefined : "chrome",
      },
    },
  ],
  webServer: [
    {
      command: `uv run --no-sync --directory "${path.join(repoRoot, "apps/ai-engine")}" uvicorn api.main:app --host 127.0.0.1 --port 8100`,
      url: "http://127.0.0.1:8100/health",
      reuseExistingServer: false,
      timeout: 30_000,
      env: {
        MOCK_AI: "true",
        USE_POSTGRES_STORAGE: "false",
        SQLITE_DB_PATH: e2eSqlitePath,
        CORS_ORIGINS: "http://127.0.0.1:3100,http://localhost:3100",
      },
    },
    {
      command: "npx next dev --port 3100",
      url: "http://127.0.0.1:3100",
      reuseExistingServer: false,
      timeout: 45_000,
      env: {
        NEXT_PUBLIC_API_BASE_URL: "http://127.0.0.1:8100",
      },
    },
  ],
});
