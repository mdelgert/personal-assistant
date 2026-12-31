import { expect, type Page, test } from "@playwright/test";
import type { ServerInfo, Setting, ToolInfo } from "../src/api-types";
import { settings } from "./helpers";

// Two servers with many tools. The answers are made up, so nothing here changes other tests.
test.use({ baseURL: "http://localhost:8733" });

const LONG = "Looks through every page it knows about, newest first, and gives back what fits. ";

async function madeUp(page: Page) {
  const server = (name: string): ServerInfo => ({
    name,
    url: `https://tools.example/a/rather/long/address/for/${name}/mcp`,
    trusted: true,
    has_token: false,
    about: "",
    state: "ready",
  });
  const tool = (server: string, number: number): ToolInfo => ({
    server,
    name: `tool_${number}`,
    model_name: `${server}_tool_${number}`,
    title: number === 7 ? "Search the archive" : `Tool ${number}`,
    description: number === 1 ? LONG.repeat(6) : "Does one small thing.",
    hints: { read_only: number <= 9 },
    read_only: number <= 9,
    setting: "always_ask",
    reviewed: true,
    lock: null,
    fingerprint: "same",
  });
  const servers = ["library", "office"];
  const tools = servers.flatMap((name) =>
    Array.from({ length: 18 }, (_, index) => tool(name, index + 1)),
  );
  await page.route("**/api/servers", (route) => route.fulfill({ json: servers.map(server) }));
  await page.route("**/api/servers/removed", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/tools", (route) => {
    if (route.request().method() === "PUT") {
      const changes: { server: string; name: string; setting: Setting }[] = route
        .request()
        .postDataJSON();
      for (const change of changes)
        for (const each of tools)
          if (each.server === change.server && each.name === change.name)
            each.setting = change.setting;
    }
    return route.fulfill({ json: tools });
  });
}

const sizes = {
  "a computer": { width: 1280, height: 720 },
  "a phone": { width: 375, height: 667 },
};

for (const [device, viewport] of Object.entries(sizes))
  test.describe(`on ${device}`, () => {
    test.use({ viewport });

    test("servers are closed at first, and can be set without opening them", async ({ page }) => {
      await madeUp(page);
      await page.goto("/");
      // The way in is the same at every size, but the row of sections may not be there.
      await page.setViewportSize(sizes["a computer"]);
      await settings(page, "MCP connectors");
      await page.setViewportSize(viewport);
      await expect(page.getByRole("button", { name: "Add server" })).toBeInViewport({ ratio: 1 });
      await expect(page.getByRole("form", { name: "Add a server" })).toBeHidden();
      const library = page.getByRole("region", { name: "library", exact: true });
      const office = page.getByRole("region", { name: "office", exact: true });
      for (const server of [library, office]) {
        await expect(server.getByRole("switch")).toBeInViewport({ ratio: 1 });
        await expect(server.getByText("All 18 tools")).toBeInViewport({ ratio: 1 });
        await expect(server.getByRole("listitem")).toHaveCount(0);
      }
      const all = library.getByLabel("Setting for all tools in library");
      await expect(all).toBeInViewport({ ratio: 1 });
      await all.click();
      await page.getByRole("option", { name: "Blocked" }).click();
      await expect(all).toContainText("Blocked");
      await expect(library.getByRole("listitem")).toHaveCount(0);
      await expect(office.getByLabel("Setting for all tools in office")).toContainText(
        "Always ask",
      );

      const open = library.getByRole("button", { name: "Tools of library" });
      await open.click();
      await expect(open).toHaveAttribute("aria-expanded", "true");
      await expect(library.getByRole("listitem")).toHaveCount(18);
      await expect(office.getByRole("listitem")).toHaveCount(0);
      expect(await library.evaluate((card) => card.scrollWidth <= card.clientWidth)).toBe(true);
      await open.click();
      await expect(library.getByRole("listitem")).toHaveCount(0);
    });

    test("a long description opens, and tools can be found", async ({ page }) => {
      await madeUp(page);
      await page.goto("/");
      await page.setViewportSize(sizes["a computer"]);
      await settings(page, "MCP connectors");
      await page.setViewportSize(viewport);
      const library = page.getByRole("region", { name: "library", exact: true });
      await library.getByRole("button", { name: "Tools of library" }).click();
      const text = library.getByText(LONG.trim());
      const height = async () => (await text.boundingBox())?.height ?? 0;
      await expect(library.getByRole("button", { name: /^More about/ })).toHaveCount(1);
      expect(await height()).toBeLessThan(40);
      await library.getByRole("button", { name: "More about Tool 1" }).click();
      await expect.poll(height).toBeGreaterThan(40);
      await library.getByRole("button", { name: "Less about Tool 1" }).click();
      await expect.poll(height).toBeLessThan(40);

      const group = library.getByLabel("Setting for all read-only tools in library");
      await expect(group).toBeVisible();
      const find = library.getByRole("searchbox", { name: "Find a tool in library" });
      await find.fill("archive");
      await expect(library.getByRole("listitem")).toHaveCount(1);
      await expect(library.getByRole("listitem")).toContainText("Search the archive");
      // It would also set the tools that are out of sight.
      await expect(group).toHaveCount(0);
      await find.fill("nothing like this");
      await expect(library.getByText("No such tool")).toBeVisible();
      await find.fill("");
      await expect(library.getByRole("listitem")).toHaveCount(18);
    });
  });
