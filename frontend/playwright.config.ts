import { defineConfig } from "@playwright/test";
import { PASSWORD } from "./e2e/helpers";

export default defineConfig({
  testDir: "e2e",
  outputDir: "/tmp/playwright",
  forbidOnly: true,
  retries: 0,
  reporter: "list",
  use: { baseURL: "http://localhost:8730" },
  webServer: {
    command: "../scripts/dev-server.sh 8730",
    env: { PA_STATIC_DIR: "/tmp/dist", PA_DEV_PASSWORD: PASSWORD },
    url: "http://127.0.0.1:8730/api/health",
  },
});
