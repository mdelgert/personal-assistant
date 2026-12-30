import { expect, test } from "@playwright/test";
import { account, messageBox, send } from "./helpers";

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

test("instructions are saved", async ({ page }) => {
  await page.goto("/");
  await account(page, "Settings");
  const form = page.getByRole("form", { name: "Instructions" });
  await form.getByRole("textbox").fill("Use metric units.");
  await form.getByRole("button", { name: "Save" }).click();
  await expect(form.getByRole("button", { name: "Saved" })).toBeDisabled();
  await page.reload();
  await account(page, "Settings");
  await expect(form.getByRole("textbox")).toHaveValue("Use metric units.");
  await form.getByRole("textbox").fill("");
  await form.getByRole("button", { name: "Save" }).click();
  await expect(form.getByRole("button", { name: "Save" })).toBeDisabled();
});
