import { expect, type Locator, test } from "@playwright/test";

// Looks only, so it can share the server without a password.
test.use({ baseURL: "http://localhost:8733", hasTouch: true, isMobile: true });

const SECTIONS = ["Models", "Instructions", "Starters", "Voice", "MCP connectors", "About"];
const FINGER = 44;

/** What a finger would miss: smaller than it should be, or partly beyond the side of the screen. */
const misses = (dialog: Locator) =>
  dialog.evaluate((root, finger) => {
    const problems: string[] = [];
    for (const one of root.querySelectorAll<HTMLElement>(
      "button, a, input, textarea, [role=switch], [role=combobox]",
    )) {
      // A form's own copy of a control, and a checkbox, whose label takes the tap.
      if (one.ariaHidden === "true" || one.closest("label") || !one.checkVisibility()) continue;
      const box = one.getBoundingClientRect();
      let { width, height } = box;
      if (one.role === "switch") {
        // Its edges reach further than what is drawn.
        const around = getComputedStyle(one, "::after");
        width = Number.parseFloat(around.width);
        height = Number.parseFloat(around.height);
      }
      const name = one.ariaLabel || one.textContent || one.tagName;
      if (width < finger - 0.5 || height < finger - 0.5)
        problems.push(`${name}: ${width}x${height}`);
      if (box.left < 0 || box.right > innerWidth) problems.push(`${name}: off the screen`);
    }
    return problems;
  }, FINGER);

for (const [width, height] of [
  [375, 667],
  [390, 844],
  [667, 375],
  [844, 390],
] as const)
  test.describe(`${width} by ${height}`, () => {
    test.use({ viewport: { width, height } });

    test("every section of Settings fits, and can be tapped", async ({ page }) => {
      await page.goto("/");
      await page.getByRole("button", { name: "Settings" }).tap();
      const dialog = page.getByRole("dialog", { name: "Settings" });
      // Not while it still grows into place.
      await expect.poll(() => dialog.boundingBox()).toEqual({ x: 0, y: 0, width, height });
      // Upright, the list and a section take turns.
      const upright = width < height;
      const back = dialog.getByRole("button", { name: "All settings" });
      const tabs = dialog.getByRole("tab");
      for (const name of SECTIONS) {
        await expect(tabs).toHaveText(SECTIONS);
        for (const tab of await tabs.all()) await expect(tab).toBeInViewport({ ratio: 1 });
        await expect.poll(() => misses(dialog)).toEqual([]);
        await tabs.filter({ hasText: name }).tap();
        await expect(tabs).toHaveCount(upright ? 0 : SECTIONS.length);
        await expect(dialog.getByRole("heading", { name, exact: true })).toBeInViewport();
        const section = dialog.getByRole("tabpanel", { name });
        await expect(section).toBeInViewport();
        await expect(section.locator("button, a").first()).toBeVisible();
        expect(await section.evaluate((panel) => panel.scrollWidth - panel.clientWidth)).toBe(0);
        await expect.poll(() => misses(dialog)).toEqual([]);
        if (name === "MCP connectors") {
          await section.getByRole("button", { name: /^Tools of notes/ }).tap();
          await expect(section.getByRole("listitem").first()).toBeVisible();
          expect(await section.evaluate((panel) => panel.scrollWidth - panel.clientWidth)).toBe(0);
          await expect.poll(() => misses(dialog)).toEqual([]);
          await section.getByRole("button", { name: "Add server" }).tap();
          await expect.poll(() => misses(dialog)).toEqual([]);
          // Wide enough to read what is typed.
          const address = await section.getByLabel("Address").boundingBox();
          expect(address?.width).toBeGreaterThan(200);
        }
        // The end of the section can be reached too.
        await section.locator("button, a").last().scrollIntoViewIfNeeded();
        await expect(section.locator("button, a").last()).toBeInViewport({ ratio: 1 });
        if (upright) await back.tap();
        else await expect(back).toBeHidden();
      }
      const close = dialog.getByRole("button", { name: "Close" });
      await expect(close).toBeInViewport({ ratio: 1 });
      await close.tap();
      await expect(dialog).toHaveCount(0);
    });
  });
