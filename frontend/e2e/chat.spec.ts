import { expect, type Page, test } from "@playwright/test";
import { send, signIn } from "./helpers";

const replies = (page: Page) => page.locator("[data-reply]");

test.beforeEach(async ({ page }) => {
  await signIn(page);
  await page.getByRole("link", { name: "New chat" }).click();
  await expect(page.getByText("What can I help with?")).toBeVisible();
});

test("a reply streams in, and the chat is still there after a reload", async ({ page }) => {
  await send(page, "First question");
  await expect(replies(page)).toHaveText("You said:");
  await expect(replies(page)).toHaveText("You said: First question");
  await expect(page.getByRole("link", { name: "First question" })).toBeVisible();
  await page.reload();
  await expect(replies(page)).toHaveText("You said: First question");
  // The server remembers the first question, although the browser sends only the second.
  await send(page, "Second");
  await expect(replies(page).last()).toHaveText("You said: First question / Second");
  await page.goto("/");
  await expect(replies(page)).toHaveCount(2);
});

test("a new chat starts empty and the old one stays in the list", async ({ page }) => {
  await send(page, "Old chat");
  await expect(replies(page)).toHaveText("You said: Old chat");
  await page.getByRole("link", { name: "New chat" }).click();
  await expect(page.getByText("What can I help with?")).toBeVisible();
  await page.getByRole("link", { name: "Old chat" }).click();
  await expect(replies(page)).toHaveText("You said: Old chat");
  await page.goBack();
  await expect(page.getByText("What can I help with?")).toBeVisible();
});

test("Markdown is shown, and nothing in a reply runs or loads", async ({ page }) => {
  await send(page, "Rich");
  const reply = replies(page);
  await expect(reply.getByRole("cell", { name: "Lime" })).toBeVisible();
  await expect(reply.locator("strong")).toHaveText("Bold");
  await expect(reply.locator("pre code")).toHaveText('print("hello")\n');
  await expect(reply.getByRole("link", { name: "Image: A cat" })).toHaveAttribute(
    "href",
    "https://example.com/cat.png",
  );
  await expect(reply.getByText("a bad link")).not.toHaveAttribute("href", /javascript/);
  await expect(reply.locator("img, script")).toHaveCount(0);
  await expect(page).toHaveTitle("Personal assistant");
});

test("Stop keeps what was written, and the chat can go on", async ({ page }) => {
  await send(page, "Never finish");
  await expect(replies(page)).toHaveText("The beginning");
  await page.getByRole("button", { name: "Stop" }).click();
  await send(page, "Next");
  await expect(replies(page).last()).toHaveText("You said: Never finish / Next");
  await page.reload();
  await expect(replies(page)).toHaveText(["The beginning", "You said: Never finish / Next"]);
});

test("a failed reply can be tried again, even after a reload", async ({ page }) => {
  await send(page, "Fail once");
  await expect(page.getByRole("alert")).toContainText("The reply failed: the model is down");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(replies(page).last()).toHaveText("You said: Fail once");
  await send(page, "Fail once more");
  await expect(page.getByRole("alert")).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(replies(page).last()).toHaveText("You said: Fail once / Fail once more");
  await page.reload();
  await expect(replies(page)).toHaveCount(2);
});

test("a question that never reached the server can be sent again", async ({ page }) => {
  await page.route("/api/chat", (route) => route.abort(), { times: 1 });
  await send(page, "Hello");
  await expect(page.getByRole("alert")).toContainText("The server can't be reached");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(replies(page).last()).toHaveText("You said: Hello");
});

test("it works by keyboard, and a screen reader hears each reply once", async ({ page }) => {
  await page.evaluate(() => {
    const heard: string[] = [];
    Object.assign(window, { heard });
    new MutationObserver((changes) => {
      for (const change of changes) {
        const target =
          change.target instanceof Element ? change.target : change.target.parentElement;
        const live = target?.closest("[aria-live], [role=status], [role=log]");
        if (live?.textContent) heard.push(live.textContent);
      }
    }).observe(document.body, { subtree: true, childList: true, characterData: true });
  });
  // The message box has the focus as soon as the chat opens.
  await expect(page.getByLabel("Message")).toBeFocused();
  await page.keyboard.type("Line one");
  await page.keyboard.press("Shift+Enter");
  await page.keyboard.type("line two");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status")).toHaveText("You said: Line one line two");
  await expect(page.getByLabel("Message")).toBeFocused();
  const heard = await page.evaluate(() => (window as unknown as { heard: string[] }).heard);
  expect(heard).toHaveLength(1);
});
