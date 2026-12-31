import { expect, test } from "@playwright/test";
import { account, messageBox, send, settings } from "./helpers";

// Its own server, because these settings change every chat.
test.use({ baseURL: "http://localhost:8734" });

test("a service is added, used and removed", async ({ page }) => {
  await page.goto("/");
  await account(page, "Settings");
  const settings = page.getByRole("region", { name: "Models" });
  await settings.getByLabel("Kind of service").click();
  await page.getByRole("option", { name: "Works like OpenAI" }).click();
  await settings.getByLabel("Service name").fill("work");
  await settings.getByLabel("Service address").fill("https://models.example/v1");
  await settings.getByLabel("Key").fill("wrong");
  await settings.getByRole("button", { name: "Add" }).click();
  await expect(settings.getByRole("alert")).toHaveText("The service didn't accept the key");
  await settings.getByLabel("Key").fill("secret-service-key");
  await settings.getByRole("button", { name: "Add" }).click();

  await settings.getByLabel("Models from work").click();
  await page.getByRole("option", { name: "lab/big" }).click();
  await page.keyboard.press("Escape");
  await expect(settings.getByRole("group", { name: "work" })).toContainText("lab/big");
  await settings.getByLabel("Model for new chats").click();
  await page.getByRole("option", { name: "work/lab/big" }).click();
  await expect(settings.getByLabel("Model for new chats")).toContainText("work/lab/big");
  await page.keyboard.press("Escape");

  await send(page, "Hello");
  await expect(page.getByText("From afar")).toBeVisible();
  await expect(page.getByText("What you send goes to work.")).toBeVisible();
  const model = page.locator("[data-role=assistant] [data-model]");
  await expect(model).toContainText("big");
  // On a phone it moves to a line of its own.
  const desktop = page.viewportSize();
  await page.setViewportSize({ width: 320, height: 640 });
  const box = await model.boundingBox();
  expect((box?.x ?? 999) + (box?.width ?? 0)).toBeLessThanOrEqual(320);
  if (desktop) await page.setViewportSize(desktop);
  await page.reload();
  await expect(model).toContainText("big");

  await account(page, "Settings");
  await settings.getByRole("button", { name: "Remove work" }).click();
  await expect(settings.getByLabel("Model for new chats")).toContainText("first-model");
  await page.keyboard.press("Escape");
  await expect(messageBox(page)).toBeVisible();
});

test("a service without encryption can be added, with a warning", async ({ page }) => {
  await page.goto("/");
  await account(page, "Settings");
  const settings = page.getByRole("region", { name: "Models" });
  await settings.getByLabel("Kind of service").click();
  const option = page.getByRole("option", { name: "Ollama" });
  // The whole name can be read.
  const menu = page.getByRole("listbox");
  expect(await menu.evaluate((list) => list.scrollWidth <= list.clientWidth)).toBe(true);
  await expect(option).toBeInViewport({ ratio: 1 });
  await option.click();
  const address = settings.getByLabel("Service address");
  await expect(address).toHaveAttribute("placeholder", /http:\/\/<host>:11434\/v1/);
  const warning = settings.getByRole("status");
  for (const safe of ["https://box.example/v1", "http://localhost:11434/v1"]) {
    await address.fill(safe);
    await expect(warning).toHaveCount(0);
  }
  // What is wrong is said at the address, until it is edited.
  await settings.getByLabel("Service name").fill("box");
  await address.fill("https://down.example/v1");
  await settings.getByRole("button", { name: "Add" }).click();
  const problem = settings.getByRole("alert");
  await expect(problem).toHaveText("The service can't be reached");
  await expect(address).toHaveAttribute("aria-invalid", "true");
  const field = await address.boundingBox();
  const shown = await problem.boundingBox();
  expect((shown?.y ?? 0) - ((field?.y ?? 0) + (field?.height ?? 0))).toBeLessThan(20);
  await address.fill("");
  await expect(problem).toHaveCount(0);
  await address.fill("http://192.168.1.20:11434/v1");
  await expect(warning).toContainText("This connection isn't encrypted");
  await expect(warning).not.toContainText("key");
  await settings.getByLabel("Key").fill("secret-service-key");
  await expect(warning).toContainText("Your key will be sent unencrypted too.");
  await settings.getByRole("button", { name: "Add" }).click();
  await expect(settings.getByRole("group", { name: "box" })).toBeVisible();
  await settings.getByRole("button", { name: "Remove box" }).click();
  await expect(settings.getByRole("group", { name: "box" })).toHaveCount(0);
});

test("Ollama's models are chosen, and it can be turned off, removed and added", async ({
  page,
}) => {
  await page.goto("/");
  await account(page, "Settings");
  const settings = page.getByRole("region", { name: "Models" });
  const ollama = settings.getByRole("group", { name: "ollama" });
  const forNewChats = settings.getByLabel("Model for new chats");
  const offers = async (names: string[]) => {
    await forNewChats.click();
    await expect(page.getByRole("option")).toHaveText(names);
    await page.keyboard.press("Escape");
    await expect(page.getByRole("option")).toHaveCount(0);
  };
  await expect(ollama).toContainText("first-model");
  await expect(ollama).toContainText("second-model");
  await expect(ollama).toContainText("Ollama · http://127.0.0.1:11434/v1");
  await offers(["ollama/first-model", "ollama/second-model"]);

  // Take out the default. The page says what is used instead.
  await ollama.getByRole("button", { name: "Remove first-model" }).click();
  await expect(settings.getByRole("status")).toHaveText(
    "ollama/first-model is no longer offered. New chats now use ollama/second-model.",
  );
  await offers(["ollama/second-model"]);
  await settings.getByLabel("Models from ollama").click();
  await page.getByRole("option", { name: "first-model" }).click();
  await page.keyboard.press("Escape");
  await expect(ollama).toContainText("first-model");

  // Off, it keeps its models but offers none.
  const use = settings.getByRole("switch", { name: "Use ollama" });
  await use.click();
  await expect(settings.getByRole("status")).toContainText("there is no other model to use");
  await expect(use).not.toBeChecked();
  await expect(ollama).toContainText("second-model");
  await page.reload();
  await expect(messageBox(page)).toBeVisible();
  await expect(page.getByRole("combobox").first()).not.toContainText("ollama/");
  await account(page, "Settings");
  await expect(use).not.toBeChecked();
  await use.click();
  await expect(forNewChats).toContainText("ollama/second-model");

  await settings.getByRole("button", { name: "Remove ollama" }).click();
  await expect(ollama).toHaveCount(0);
  await settings.getByLabel("Kind of service").click();
  await page.getByRole("option", { name: "Ollama" }).click();
  await settings.getByRole("button", { name: "Add", exact: true }).click();
  await expect(ollama).toContainText("http://127.0.0.1:11434/v1");
  for (const model of ["first-model", "second-model"]) {
    await settings.getByLabel("Models from ollama").click();
    await page.getByRole("option", { name: model }).click();
    await page.keyboard.press("Escape");
    await expect(ollama).toContainText(model);
  }
  await forNewChats.click();
  await page.getByRole("option", { name: "first-model" }).click();
  await expect(forNewChats).toContainText("ollama/first-model");
  await expect(settings.getByRole("status")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await send(page, "Hello");
  await expect(page.getByText("You said: Hello")).toBeVisible();
});

test("the whole instructions can be edited, and the default restored", async ({ page }) => {
  await page.goto("/");
  await settings(page, "Instructions");
  const form = page.getByRole("form", { name: "Instructions" });
  const box = form.getByRole("textbox");
  const save = form.getByRole("button", { name: /^Saved?$/ });
  const restore = form.getByRole("button", { name: "Restore default" });
  await expect(box).toHaveValue(/helpful[\s\S]*Never make up/);
  const standard = await box.inputValue();
  await expect(restore).toBeDisabled();
  await expect(save).toBeDisabled();
  await box.fill("Use metric units.");
  await save.click();
  await expect(save).toHaveText("Saved");
  await expect(save).toBeDisabled();
  await page.reload();
  await settings(page, "Instructions");
  await expect(box).toHaveValue("Use metric units.");
  const sure = page.getByRole("alertdialog", { name: "Restore the default instructions?" });
  await restore.click();
  await sure.getByRole("button", { name: "Cancel" }).click();
  await expect(box).toHaveValue("Use metric units.");
  await restore.click();
  await sure.getByRole("button", { name: "Restore" }).click();
  await expect(box).toHaveValue(standard);
  await expect(restore).toBeDisabled();
  // Saving nothing gives the default too.
  await box.fill("");
  await save.click();
  await expect(box).toHaveValue(standard);
});

test("the starters can be changed, for every browser, and the default restored", async ({
  browser,
  page,
}) => {
  await page.goto("/");
  const chip = (name: string) => page.getByRole("button", { name, exact: true });
  await expect(chip("Explain Monty Hall")).toBeVisible();
  await settings(page, "Starters");
  const form = page.getByRole("form", { name: "Starters" });
  const starter = (number: number) => form.getByRole("group", { name: `Starter ${number}` });
  const names = form.getByRole("textbox", { name: "Name" });
  const save = form.getByRole("button", { name: /^Saved?$/ });
  const add = form.getByRole("button", { name: "Add" });
  await expect(names).toHaveCount(5);
  await expect(form.getByRole("button", { name: "Restore default" })).toBeDisabled();

  await starter(1).getByRole("button", { name: "Remove" }).click();
  await starter(1).getByRole("textbox", { name: "Name" }).fill("Dinner");
  await starter(2).getByRole("button", { name: "Move up" }).click();
  for (let count = 4; count < 16; count++) await add.click();
  await expect(add).toBeDisabled();
  await save.click();
  await expect(form.getByRole("alert")).toHaveText("Each starter needs a name and a prompt");
  for (let count = 16; count > 5; count--)
    await starter(count).getByRole("button", { name: "Remove" }).click();
  await starter(5).getByRole("textbox", { name: "Name" }).fill("Greet");
  await starter(5).getByRole("textbox", { name: "Prompt" }).fill("Say hello");
  await save.click();
  await expect(save).toHaveText("Saved");

  const other = await browser.newContext({ baseURL: new URL(page.url()).origin });
  const second = await other.newPage();
  await second.goto("/");
  await second.getByRole("button", { name: "Greet", exact: true }).click();
  await expect(second.locator("[data-role=user]")).toContainText("Say hello");
  await other.close();

  await form.getByRole("button", { name: "Restore default" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Restore" }).click();
  await expect(names).toHaveCount(5);
  await page.keyboard.press("Escape");
  await expect(chip("Greet")).toHaveCount(0);
  const chips = page.getByRole("button", { name: /^(Plan|Explain|Compare|Write|Dinner)/ });
  await expect(chips).toHaveText([
    "Plan a road trip",
    "Plan a dinner party",
    "Explain Monty Hall",
    "Compare in a table",
    "Write some code",
  ]);
});

test("the gear in the message box opens settings, and saving there sends no message", async ({
  page,
}) => {
  await page.goto("/");
  await messageBox(page).fill("Not sent yet");
  await page.getByRole("button", { name: "Settings" }).click();
  await page.getByRole("tab", { name: "Instructions" }).click();
  const form = page.getByRole("form", { name: "Instructions" });
  await form.getByRole("textbox").fill("Be brief.");
  await form.getByRole("button", { name: "Save" }).click();
  await expect(form.getByRole("button", { name: "Saved" })).toBeDisabled();
  await form.getByRole("textbox").fill("");
  await form.getByRole("button", { name: "Save" }).click();
  await expect(form.getByRole("textbox")).toHaveValue(/helpful/);
  await page.keyboard.press("Escape");
  await expect(messageBox(page)).toHaveValue("Not sent yet");
  await expect(page.locator('[data-role="user"]')).toHaveCount(0);
});

test("one screen has every setting, and keeps what is half typed", async ({ page }) => {
  await page.goto("/");
  await account(page, "Settings");
  const dialog = page.getByRole("dialog", { name: "Settings" });
  await expect(dialog.getByRole("tab")).toHaveText([
    "Models",
    "Instructions",
    "Starters",
    "Voice",
    "MCP connectors",
    "About",
  ]);
  await dialog.getByRole("tab", { name: "Instructions" }).click();
  await dialog.getByRole("textbox", { name: "Instructions" }).fill("Half a thou");
  await dialog.getByRole("tab", { name: "MCP connectors" }).click();
  await expect(dialog.getByRole("region", { name: "clock", exact: true })).toBeVisible();
  await expect(dialog.getByRole("textbox", { name: "Instructions" })).toBeHidden();
  await dialog.getByRole("tab", { name: "About" }).click();
  await expect(dialog.getByText(/^Version/)).toBeVisible();
  // The section from before is gone at once, not a moment later.
  const together = await dialog
    .getByRole("tab", { name: "Voice" })
    .evaluate(async (tab: HTMLElement) => {
      let most = 0;
      tab.click();
      for (let frame = 0; frame < 20; frame++) {
        await new Promise(requestAnimationFrame);
        const panels = [...document.querySelectorAll<HTMLElement>("[role=tabpanel]")];
        most = Math.max(most, panels.filter((panel) => panel.offsetHeight > 0).length);
      }
      return most;
    });
  expect(together).toBe(1);
  // On a phone every section can still be reached.
  await page.setViewportSize({ width: 320, height: 640 });
  const menu = dialog.getByRole("combobox", { name: "Section" });
  await menu.click();
  await page.getByRole("option", { name: "Instructions" }).click();
  await expect(dialog.getByRole("textbox", { name: "Instructions" })).toHaveValue("Half a thou");
  // The section is below the menu and as wide as the screen allows.
  const above = await menu.boundingBox();
  const section = await dialog.getByRole("tabpanel", { name: "Instructions" }).boundingBox();
  expect(section?.y).toBeGreaterThan((above?.y ?? 0) + (above?.height ?? 0));
  expect(section?.width).toBeGreaterThan(220);
  await menu.click();
  await page.getByRole("option", { name: "About" }).click();
  await expect(dialog.getByText(/^Version/)).toBeInViewport();
});
