import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The source folder is mounted read-only in the test container, so output goes to /tmp.
export default defineConfig({
  plugins: [react()],
  cacheDir: "/tmp/vite",
  build: { outDir: "/tmp/dist", emptyOutDir: true, license: { fileName: "licenses.json" } },
  server: { host: "localhost", proxy: { "/api": "http://127.0.0.1:8720" } },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.tsx"],
    setupFiles: "src/test-setup.ts",
    fsModuleCache: false,
  },
});
