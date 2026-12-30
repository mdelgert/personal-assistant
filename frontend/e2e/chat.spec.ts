import { expect, type Page, test } from "@playwright/test";
import { messageBox, send, signIn } from "./helpers";

const GREETING = "How can I help you today?";
const replies = (page: Page) => page.locator("[data-reply]");
const thread = (page: Page, name: string) => page.getByRole("button", { name, exact: true });

async function threadMenu(page: Page, item: string) {
  await page.getByRole("button", { name: "Thread actions" }).first().click();
  await page.getByRole("menuitem", { name: item, exact: true }).click();
}

test.beforeEach(async ({ page }) => {
  await signIn(page);
  await expect(page.getByText(GREETING)).toBeVisible();
});

test("a reply streams in, and the chat is still there after a reload", async ({ page }) => {
  await send(page, "First question");
  await expect(replies(page)).toHaveText("You said:");
  await expect(replies(page)).toHaveText("You said: First question");
  await expect(thread(page, "First question")).toBeVisible();
  await page.reload();
  await expect(replies(page)).toHaveText("You said: First question");
  // The server remembers the first question, although the browser sends only the second.
  await send(page, "Second");
  await expect(replies(page).last()).toHaveText("You said: First question / Second");
  await page.reload();
  await expect(replies(page)).toHaveCount(2);
});

test("a new chat starts empty and the old one stays in the list", async ({ page }) => {
  await send(page, "Old chat");
  await expect(replies(page)).toHaveText("You said: Old chat");
  await page.getByRole("button", { name: "New thread" }).click();
  await expect(page.getByText(GREETING)).toBeVisible();
  await thread(page, "Old chat").click();
  await expect(replies(page)).toHaveText("You said: Old chat");
  await page.goBack();
  await expect(page.getByText(GREETING)).toBeVisible();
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
  await page.getByRole("button", { name: "Stop generating" }).click();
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
  await expect(messageBox(page)).toBeFocused();
  await page.keyboard.type("Line one");
  await page.keyboard.press("Shift+Enter");
  await page.keyboard.type("line two");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status")).toHaveText("You said: Line one line two");
  await expect(messageBox(page)).toBeFocused();
  const heard = await page.evaluate(() => (window as unknown as { heard: string[] }).heard);
  expect(heard).toHaveLength(1);
});

test("a thread can be renamed, pinned, archived, found and deleted", async ({ page }) => {
  await send(page, "Name me");
  await expect(replies(page)).toHaveText("You said: Name me");
  await threadMenu(page, "Rename");
  await page.getByLabel("Rename thread").fill("Garden plans");
  await page.getByLabel("Rename thread").press("Enter");
  await expect(thread(page, "Garden plans")).toBeVisible();
  await threadMenu(page, "Pin");
  await expect(page.getByText("Pinned", { exact: true })).toBeVisible();
  await page.reload();
  await expect(thread(page, "Garden plans")).toBeVisible();
  await expect(page.getByText("Pinned", { exact: true })).toBeVisible();

  await page.getByPlaceholder("Search threads").fill("nothing like it");
  await expect(thread(page, "Garden plans")).toHaveCount(0);
  await page.getByPlaceholder("Search threads").fill("garden");
  await expect(thread(page, "Garden plans")).toBeVisible();
  await page.getByPlaceholder("Search threads").fill("");

  await threadMenu(page, "Archive");
  await page.getByRole("button", { name: /^Archived/ }).click();
  await thread(page, "Garden plans").hover();
  await page.getByRole("button", { name: "Thread actions" }).last().click();
  await page.getByRole("menuitem", { name: "Unarchive" }).click();
  await thread(page, "Garden plans").click();
  await expect(replies(page)).toHaveText("You said: Name me");
  await threadMenu(page, "Delete");
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(thread(page, "Garden plans")).toBeVisible();
  await threadMenu(page, "Delete");
  await page.getByRole("button", { name: "Delete chat" }).click();
  await expect(thread(page, "Garden plans")).toHaveCount(0);
  await page.reload();
  await expect(page.getByText(GREETING)).toBeVisible();
  await expect(thread(page, "Garden plans")).toHaveCount(0);
});

test("the model can be changed, and the chat remembers it", async ({ page }) => {
  await send(page, "Which model");
  await expect(replies(page)).toHaveText("You said: Which model");
  await page.getByRole("combobox").click();
  await page.getByRole("option", { name: "second-model" }).click();
  await send(page, "And now");
  await expect(replies(page).last()).toHaveText("The second model answered");
  await page.reload();
  await expect(page.getByRole("combobox")).toHaveText("second-model");
});

test("a reply can be written again, rated, and followed up", async ({ page }) => {
  await send(page, "Rate me");
  await expect(replies(page)).toHaveText("You said: Rate me");
  await page.getByRole("button", { name: "Regenerate response" }).click();
  await expect(page.getByRole("button", { name: "Stop generating" })).toBeVisible();
  await expect(replies(page)).toHaveText("You said: Rate me");
  await page.getByRole("button", { name: "Good response" }).click();
  await expect(page.getByRole("button", { name: "Positive feedback submitted" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Positive feedback submitted" })).toBeVisible();
  await expect(replies(page)).toHaveCount(1);
  await send(page, "More");
  await page.getByRole("button", { name: "Tell me more" }).click();
  await expect(replies(page).last()).toHaveText("You said: Rate me / More / Tell me more");
});

test("an edited question replaces what followed it", async ({ page }) => {
  await send(page, "Tpyo");
  await expect(replies(page)).toHaveText("You said: Tpyo");
  await page.locator("[data-role=user]").hover();
  await page.getByRole("button", { name: "Edit message" }).click();
  await page.getByLabel("Edit message").fill("Typo");
  await page.getByRole("button", { name: "Update" }).click();
  await expect(replies(page)).toHaveText("You said: Typo");
  await page.reload();
  await expect(replies(page)).toHaveText("You said: Typo");
});

test("the context counter and the sidebar work", async ({ page }) => {
  await send(page, "Count");
  await expect(page.getByText(/^\d+(\.\d+k)? \/ \d/)).toBeVisible();
  await page.getByRole("button", { name: "Collapse threads" }).click();
  await expect(page.getByRole("button", { name: "New thread" })).toBeHidden();
  await page.getByRole("button", { name: "Show threads" }).click();
  await expect(page.getByRole("button", { name: "New thread" })).toBeVisible();
});

test("an address of a chat that is gone opens a new one", async ({ page }) => {
  await page.goto("/?chat=gone");
  await expect(messageBox(page)).toBeVisible();
  await send(page, "Still works");
  await expect(replies(page)).toHaveText("You said: Still works");
});
