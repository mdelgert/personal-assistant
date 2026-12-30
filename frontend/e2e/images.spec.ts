import { expect, type Page, test } from "@playwright/test";
import { messageBox, send, signIn } from "./helpers";

const reply = (page: Page) => page.locator("[data-reply]").last();
const shown = (page: Page) => page.locator("[data-role=user] img");

/** A real picture, drawn by the browser. */
const draw = (page: Page) =>
  page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 80;
    canvas.height = 60;
    const context = canvas.getContext("2d");
    if (context) {
      context.fillStyle = "red";
      context.fillRect(0, 0, 80, 60);
    }
    return canvas.toDataURL("image/png").split(",")[1] ?? "";
  });

async function pick(page: Page, name = "red.png") {
  const buffer = Buffer.from(await draw(page), "base64");
  const chooser = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Add image" }).click();
  await (await chooser).setFiles({ name, mimeType: "image/png", buffer });
}

test.beforeEach(async ({ page }) => {
  await signIn(page);
  await expect(messageBox(page)).toBeVisible();
});

test("a picked image is sent, and is still there after a reload", async ({ page }) => {
  await pick(page);
  await expect(page.getByRole("button", { name: "Preview red.png" })).toBeVisible();
  await send(page, "What is this?");
  await expect(reply(page)).toHaveText("You said: What is this? (image/png)");
  await expect(shown(page)).toBeVisible();
  await page.reload();
  await expect(shown(page)).toBeVisible();
  await shown(page).click();
  const large = page.getByRole("dialog").locator("img");
  await expect(large).toBeVisible();
  expect(await large.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBe(80);
});

test("an image can be pasted, removed, and kept when the message is edited", async ({ page }) => {
  const paste = async () => {
    const data = await draw(page);
    await messageBox(page).evaluate((box, base64) => {
      const bytes = Uint8Array.from(atob(base64), (letter) => letter.charCodeAt(0));
      const clipboardData = new DataTransfer();
      clipboardData.items.add(new File([bytes], "pasted.png", { type: "image/png" }));
      box.dispatchEvent(new ClipboardEvent("paste", { clipboardData, bubbles: true }));
    }, data);
  };
  const preview = page.getByRole("button", { name: "Preview pasted.png" });
  await paste();
  await expect(preview).toBeVisible();
  await page.getByRole("button", { name: "Remove pasted.png" }).click();
  await expect(preview).toHaveCount(0);
  await paste();
  await expect(preview).toBeVisible();
  await send(page, "Before");
  await expect(reply(page)).toHaveText("You said: Before (image/png)");
  await page.locator("[data-role=user]").hover();
  await page.getByRole("button", { name: "Edit message" }).click();
  await page.getByRole("textbox", { name: "Edit message" }).fill("After");
  await page.getByRole("button", { name: "Update" }).click();
  await expect(reply(page)).toHaveText("You said: After (image/png)");
});

test("a model that can't see images says so", async ({ page }) => {
  await page
    .getByRole("combobox")
    .or(page.getByRole("button", { name: "first-model" }))
    .first()
    .click();
  await page.getByRole("option", { name: "second-model" }).click();
  await expect(page.getByRole("button", { name: "Add image" })).toBeDisabled();
  await expect(page.getByTitle("This model can't see images")).toBeVisible();
});
