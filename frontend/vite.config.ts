import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { findPackageJSON } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

// Vite's list of licenses covers only JavaScript. These put styles and fonts in the page.
const STYLES = [
  "@fontsource-variable/jetbrains-mono",
  "@fontsource-variable/public-sans",
  "tailwindcss",
  "tw-animate-css",
  "tw-shimmer",
];

function styleLicenses(): Plugin {
  return {
    name: "style-licenses",
    writeBundle({ dir = "" }) {
      const list = path.join(dir, "licenses.json");
      const packages = STYLES.map((name) => {
        // The test container keeps its packages outside this folder, and Node finds them there.
        const folder = path.dirname(findPackageJSON(name, import.meta.url) ?? "");
        const { version, license } = JSON.parse(
          readFileSync(path.join(folder, "package.json"), "utf8"),
        );
        const file = readdirSync(folder).find((each) => /^licen[sc]e/i.test(each));
        const text = file && readFileSync(path.join(folder, file), "utf8");
        return { name, version, identifier: license, text };
      });
      const scripts = JSON.parse(readFileSync(list, "utf8"));
      writeFileSync(list, JSON.stringify([...scripts, ...packages], null, 2));
    },
  };
}

// The source folder is mounted read-only in the test container, so output goes to /tmp.
export default defineConfig({
  plugins: [react(), tailwindcss(), styleLicenses()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
      // Left out in pnpm-workspace.yaml.
      "@daily-co/daily-js": fileURLToPath(new URL("./src/voice/no-daily.ts", import.meta.url)),
    },
  },
  cacheDir: "/tmp/vite",
  build: {
    outDir: "/tmp/dist",
    emptyOutDir: true,
    license: { fileName: "licenses.json" },
    // The page's security policy blocks fonts written into the stylesheet.
    assetsInlineLimit: 0,
  },
  server: { host: "localhost", proxy: { "/api": { target: "http://127.0.0.1:8720", ws: true } } },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.tsx"],
    setupFiles: "src/test-setup.ts",
    fsModuleCache: false,
  },
});
