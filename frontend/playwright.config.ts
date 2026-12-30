import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  outputDir: "/tmp/playwright",
  forbidOnly: true,
  retries: 0,
  reporter: "list",
  use: { baseURL: "http://127.0.0.1:8730" },
  webServer: {
    command: "uvicorn personal_assistant.api:app --port 8730",
    env: { PA_STATIC_DIR: "/tmp/dist" },
    url: "http://127.0.0.1:8730/api/health",
  },
});
