import { expect, type Locator, type Page, test } from "@playwright/test";
import { messageBox, send, signIn } from "./helpers";

const reply = (page: Page) => page.locator("[data-reply]").last();
const shown = (page: Page) => page.locator("[data-role=user] img");

/** A real picture, drawn by the browser: 80 by 60, or 60 by 80 the way a phone saves it. */
async function draw(page: Page, type = "image/png") {
  const base64 = await page.evaluate((type) => {
    const canvas = document.createElement("canvas");
    canvas.width = 80;
    canvas.height = 60;
    const context = canvas.getContext("2d");
    if (context) {
      context.fillStyle = "red";
      context.fillRect(0, 0, 80, 60);
    }
    return canvas.toDataURL(type).split(",")[1] ?? "";
  }, type);
  const picture = Buffer.from(base64, "base64");
  if (type !== "image/jpeg") return picture;
  // A camera notes which way it was held. This one says "turn a quarter".
  const turned = "ffe100224578696600004d4d002a00000008000101120003000000010006000000000000";
  return Buffer.concat([picture.subarray(0, 2), Buffer.from(turned, "hex"), picture.subarray(2)]);
}

async function pick(page: Page, name: string, mimeType: string, buffer: Buffer) {
  const chooser = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Add files" }).click();
  await (await chooser).setFiles({ name, mimeType, buffer });
}

const sizeOf = (image: Locator) =>
  image.evaluate((each: HTMLImageElement) => [each.naturalWidth, each.naturalHeight]);

test.beforeEach(async ({ page }) => {
  await signIn(page);
  await expect(messageBox(page)).toBeVisible();
});

test("a picked image is sent, and is still there after a reload", async ({ page }) => {
  await pick(page, "red.png", "image/png", await draw(page));
  await expect(page.getByRole("button", { name: "Preview red.png" })).toBeVisible();
  await send(page, "What is this?");
  await expect(reply(page)).toHaveText("You said: What is this? (image/png)");
  await expect(shown(page)).toBeVisible();
  await page.reload();
  await expect(shown(page)).toBeVisible();
  await shown(page).click();
  const large = page.getByRole("dialog").locator("img");
  await expect(large).toBeVisible();
  expect(await sizeOf(large)).toEqual([80, 60]);
});

test("a photo is the right way up, and a broken file can't be sent", async ({ page }) => {
  await pick(page, "broken.png", "image/png", Buffer.from("not a picture"));
  await expect(page.getByLabel("Preview broken.png, upload failed")).toBeVisible();
  await send(page, "Which way up?");
  await expect(messageBox(page)).toHaveValue("Which way up?");
  await expect(page.locator("[data-role=user]")).toHaveCount(0);
  await page.getByRole("button", { name: "Remove broken.png" }).click();
  await pick(page, "photo.jpg", "image/jpeg", await draw(page, "image/jpeg"));
  await expect(page.getByRole("button", { name: "Preview photo.jpg" })).toBeVisible();
  await send(page, "Which way up?");
  await expect(reply(page)).toHaveText("You said: Which way up? (image/jpeg)");
  await page.reload();
  await expect(shown(page)).toBeVisible();
  expect(await sizeOf(shown(page))).toEqual([60, 80]);
});

test("an image can be pasted, removed, and kept when the message is edited", async ({ page }) => {
  const paste = async () => {
    const data = (await draw(page)).toString("base64");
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
  await expect(page.getByTitle("Add text files")).toBeVisible();
  const problem = page.getByRole("alert");
  await pick(page, "red.png", "image/png", await draw(page));
  await expect(problem).toHaveText("This model can't see images");
  await expect(page.getByRole("button", { name: "Remove red.png" })).toHaveCount(0);
  await pick(page, "notes.md", "", Buffer.from("# Notes"));
  await expect(page.getByLabel("Document attachment notes.md")).toBeVisible();
  await expect(problem).toHaveCount(0);
  await send(page, "Read this");
  await expect(reply(page)).toHaveText("The second model answered");
});

test("a text file is sent as text with its name, and shown as a file", async ({ page }) => {
  const file = page.locator("[data-role=user]").getByLabel("File attachment README.md");
  const bubble = page.locator("[data-role=user]").last();
  await pick(page, "README.md", "text/markdown", Buffer.from("The code is blue."));
  await expect(page.getByLabel("Document attachment README.md")).toBeVisible();
  await send(page, "Before");
  await expect(reply(page)).toContainText("The code is blue.");
  await expect(reply(page)).toContainText("README.md");
  await expect(file).toBeVisible();
  await expect(bubble).not.toContainText("The code is blue.");
  await page.reload();
  await expect(file).toBeVisible();
  await expect(bubble).not.toContainText("The code is blue.");
  await bubble.hover();
  await page.getByRole("button", { name: "Edit message" }).click();
  await expect(page.getByRole("textbox", { name: "Edit message" })).toHaveValue("Before");
  await page.getByRole("textbox", { name: "Edit message" }).fill("After");
  await page.getByRole("button", { name: "Update" }).click();
  await expect(reply(page)).toContainText("You said: After");
  await expect(reply(page)).toContainText("The code is blue.");
});

test("a file that isn't text, is too large or of another kind says so", async ({ page }) => {
  const problem = page.getByRole("alert");
  await pick(page, "tool.txt", "text/plain", Buffer.from([0x7f, 0x45, 0x4c, 0x46, 0, 0]));
  await expect(problem).toHaveText("tool.txt isn't a text file");
  await send(page, "Read this");
  await expect(page.locator("[data-role=user]")).toHaveCount(0);
  await page.getByRole("button", { name: "Remove tool.txt" }).click();
  await expect(problem).toHaveCount(0);
  await pick(page, "long.log", "", Buffer.alloc(256 * 1024 + 1, "a"));
  await expect(problem).toHaveText("A text file can be at most 256 KB");
  await page.getByRole("button", { name: "Remove long.log" }).click();
  await pick(page, "paper.pdf", "application/pdf", Buffer.from("%PDF-1.7"));
  await expect(problem).toHaveText("Only images and text files can be attached");
});
