import { resolve } from "node:path";
import { defineConfig } from "@playwright/test";
import { PASSWORD } from "./e2e/helpers";

// scripts/test-external.sh runs the three apps itself, from the published image.
const itsOwnApps = !process.env.PA_APPS_RUN_ELSEWHERE;

export default defineConfig({
  testDir: "e2e",
  outputDir: "/tmp/playwright",
  forbidOnly: true,
  retries: 0,
  timeout: 15_000,
  reporter: "list",
  use: {
    baseURL: "http://localhost:8730",
    launchOptions: {
      // The browser's own made-up microphone. It hears a recorded question, once.
      args: [
        "--use-fake-device-for-media-stream",
        "--use-fake-ui-for-media-stream",
        // One test has a browser that holds sound back until a click.
        "--autoplay-policy=no-user-gesture-required",
        `--use-file-for-fake-audio-capture=${resolve("../backend/tests/recordings/question.wav")}%noloop`,
      ],
    },
  },
  webServer: [
    ...(itsOwnApps
      ? [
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
            // The same app without a password.
            command: "../scripts/dev-server.sh 8733",
            env: {
              PA_STATIC_DIR: "/tmp/dist",
              PA_DEV_APP: "tests.browser_app:app",
              PYTHONPATH: "../backend/src:../backend",
            },
            url: "http://127.0.0.1:8733/api/health",
          },
          {
            // Another one, for the settings that change every chat.
            command: "../scripts/dev-server.sh 8734",
            env: {
              PA_STATIC_DIR: "/tmp/dist",
              PA_DEV_APP: "tests.browser_app:app",
              PYTHONPATH: "../backend/src:../backend",
            },
            url: "http://127.0.0.1:8734/api/health",
          },
        ]
      : []),
    {
      // An MCP server to add in the page, at http://127.0.0.1:8731/mcp.
      command: "python -m personal_assistant.notes_server /tmp/web-notes.json 8731",
      env: { PYTHONPATH: "../backend/src" },
      port: 8731,
    },
    {
      // One that needs a sign-in, at http://127.0.0.1:8732/mcp. It approves at once.
      command: "python -m tests.oauth_server 8732",
      env: { PYTHONPATH: "../backend/src:../backend" },
      port: 8732,
    },
  ],
});
