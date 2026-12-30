import { defineConfig } from "@playwright/test";
import { PASSWORD } from "./e2e/helpers";

export default defineConfig({
  testDir: "e2e",
  outputDir: "/tmp/playwright",
  forbidOnly: true,
  retries: 0,
  timeout: 15_000,
  reporter: "list",
  use: { baseURL: "http://localhost:8730" },
  webServer: [
    {
      command: "../scripts/dev-server.sh 8730",
      env: {
        PA_STATIC_DIR: "/tmp/dist",
        PA_DEV_PASSWORD: PASSWORD,
        PA_DEV_APP: "tests.browser_app:app",
        PYTHONPATH: "../backend/src:../backend",
      },
      url: "http://127.0.0.1:8730/api/health",
    },
    {
      // An MCP server to add in the page, at http://127.0.0.1:8731/mcp.
      command: "python -m personal_assistant.notes_server /tmp/web-notes.json 8731",
      env: { PYTHONPATH: "../backend/src" },
      port: 8731,
    },
  ],
});
