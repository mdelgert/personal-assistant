import { expect, type Page, test } from "@playwright/test";
import { messageBox, send, settings, signIn } from "./helpers";

// These use the built-in test server, which runs as its own process.
const reply = (page: Page) => page.locator("[data-reply]").last();
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const pick = async (page: Page, label: string, setting: string) => {
  await page.getByLabel(label, { exact: true }).click();
  await page.getByRole("option", { name: setting }).click();
  // The next menu can't open while this one fades out.
  await expect(page.getByRole("listbox")).toHaveCount(0);
};

/** The form to add a server, which a button at the top opens. */
const adding = async (page: Page) => {
  await button(page, "Add server").click();
  return page.getByRole("form", { name: "Add a server" });
};

/** Its tools are out of sight until then. */
const show = (page: Page, server: string) =>
  page.getByRole("button", { name: new RegExp(`^Tools of ${server}\\b`) }).click();

test.describe.configure({ mode: "serial" });

test.beforeEach(async ({ page }) => {
  await signIn(page);
  await expect(messageBox(page)).toBeVisible();
});

test("a read-only tool runs, and shows what it was given and what it said", async ({ page }) => {
  await send(page, 'Use read_note {"name": "shopping"}');
  await expect(reply(page)).toContainText("The tool said: milk and eggs");
  await page.getByText("ran Read a note", { exact: true }).click();
  await expect(page.getByRole("definition")).toHaveText(["shopping", "milk and eggs"]);
  await page.reload();
  await expect(page.getByText("ran Read a note", { exact: true })).toBeVisible();
});

test("a tool that deletes asks each time, even after a reload", async ({ page }) => {
  await send(page, 'Use delete_note {"name": "garage"}');
  await expect(button(page, "Allow once")).toBeVisible();
  await expect(button(page, "Always allow")).toHaveCount(0);
  await expect(page.getByRole("definition")).toHaveText("garage");
  await button(page, "Deny").click();
  await expect(page.getByText("denied Delete a note", { exact: true })).toBeVisible();

  await send(page, 'Use delete_note {"name": "garage"}');
  await expect(button(page, "Allow once")).toBeVisible();
  await page.reload();
  await button(page, "Allow once").click();
  await expect(reply(page)).toContainText("The tool said: Deleted garage.");
  await page.reload();
  await expect(reply(page)).toContainText("The tool said: Deleted garage.");
  await expect(page.locator("[data-role=assistant]")).toHaveCount(2);
});

test("Always allow stops the questions, and Settings can bring them back", async ({ page }) => {
  await send(page, 'Use save_note {"name": "one", "text": "1"}');
  await button(page, "Always allow").click();
  await expect(reply(page)).toContainText("The tool said: Saved one.");
  await send(page, 'Use save_note {"name": "two", "text": "2"}');
  await expect(reply(page)).toContainText("The tool said: Saved two.");

  await settings(page, "MCP connectors");
  const setting = page.getByLabel("Setting for Save a note");
  await expect(setting).toHaveCount(0);
  await show(page, "notes");
  await expect(setting).toContainText("Always allow");
  await pick(page, "Setting for Save a note", "Blocked");
  await expect(setting).toContainText("Blocked");
  await page.keyboard.press("Escape");
  await send(page, 'Use save_note {"name": "three", "text": "3"}');
  await expect(reply(page)).toContainText("The owner has blocked this tool");
});

test("a tool that says nothing about itself is Unreviewed until it is looked at", async ({
  page,
}) => {
  await send(page, "Use tidy_notes {}");
  await expect(button(page, "Allow once")).toBeVisible();
  await expect(button(page, "Always allow")).toHaveCount(0);

  await settings(page, "MCP connectors");
  // A closed server says so too.
  await expect(page.getByText("1 unreviewed")).toBeVisible();
  await show(page, "notes");
  await expect(page.getByText("Unreviewed", { exact: true })).toHaveCount(1);
  await page.getByRole("button", { name: "Mark Tidy notes as reviewed" }).click();
  await expect(page.getByText("Unreviewed", { exact: true })).toHaveCount(0);
  await expect(page.getByText("1 unreviewed")).toHaveCount(0);
  await page.keyboard.press("Escape");

  // The waiting question went with the message that was sent instead of an answer.
  await send(page, "Use tidy_notes {}");
  await expect(button(page, "Always allow")).toBeVisible();
  await expect(button(page, "Allow once")).toHaveCount(1);
  await button(page, "Allow once").click();
  await expect(reply(page)).toContainText("The notes are in order.");
});

test("Manual is the only mode", async ({ page }) => {
  await button(page, "Mode: Manual").click();
  await expect(page.getByRole("menuitemradio", { name: /^Manual/ })).toBeChecked();
  await expect(page.getByRole("menuitemradio", { name: /^Auto \(not available\)/ })).toBeDisabled();
});

test("a server can be added, used and removed", async ({ page }) => {
  await settings(page, "MCP connectors");
  const form = await adding(page);
  await form.getByLabel("Name").fill("notes");
  await form.getByLabel("Address").fill("http://127.0.0.1:8731/mcp");
  await button(page, "Add").click();
  await expect(page.getByRole("alert")).toHaveText("There is already a server with this name");

  await form.getByLabel("Name").fill("web");
  await form.getByRole("checkbox").check();
  await button(page, "Add").click();
  const web = page.getByRole("region", { name: "web", exact: true });
  await expect(web.getByText("http://127.0.0.1:8731/mcp")).toBeVisible();
  await show(page, "web");
  await expect(web.getByLabel("Setting for Read a note")).toContainText("Always allow");
  await expect(web.getByLabel("Setting for Delete a note")).toContainText("Always ask");
  // It closes, and is empty the next time.
  await expect(form).toBeHidden();
  await adding(page);
  await expect(form.getByLabel("Name")).toHaveValue("");
  await button(page, "Cancel").click();

  await web.getByRole("switch", { name: "Use web" }).click();
  await expect(web.getByLabel("Setting for Read a note")).toHaveCount(0);
  await web.getByRole("switch", { name: "Use web" }).click();
  await expect(web.getByLabel("Setting for Read a note")).toContainText("Always allow");

  await page.keyboard.press("Escape");
  await send(page, 'Use web:read_note {"name": "garage"}');
  await expect(reply(page)).toContainText("The tool said: The spare key is on the hook");
  await page.reload();
  await settings(page, "MCP connectors");
  await show(page, "web");
  page.once("dialog", (dialog) => dialog.accept());
  await button(page, "Delete web").click();
  await expect(web).toHaveCount(0);
  await expect(page.getByRole("region", { name: "notes", exact: true })).toBeVisible();
});

test("a demo server brings its starter, and takes it away", async ({ page }) => {
  await settings(page, "Starters");
  const names = page.getByRole("form", { name: "Starters" }).getByRole("textbox", { name: "Name" });
  await expect(names).toHaveCount(5);
  const section = (name: string) => page.getByRole("tab", { name }).click();
  await section("MCP connectors");
  const form = await adding(page);
  await form.getByLabel("Name").fill("time");
  await form.getByLabel("Address").fill("http://127.0.0.1:8731/mcp");
  await button(page, "Add").click();
  await expect(page.getByRole("region", { name: "time", exact: true })).toBeVisible();
  await section("Starters");
  await expect(names).toHaveCount(6);
  await expect(names.last()).toHaveValue("Time in Tokyo");
  // What is half typed stays when the servers change.
  await names.first().fill("Half a thou");
  await section("MCP connectors");
  await page.getByRole("switch", { name: "Use time" }).click();
  await expect(page.getByText("Off. The assistant can't use its tools.")).toBeVisible();
  await section("Starters");
  await expect(names.first()).toHaveValue("Half a thou");
  await section("MCP connectors");
  await page.getByRole("switch", { name: "Use time" }).click();
  await expect(page.getByLabel("Setting for all tools in time")).toBeVisible();
  // It isn't trusted, so what it calls read-only is neither that nor a tool that writes.
  await show(page, "time");
  const group = (title: string) => page.getByRole("region", { name: `${title} in time` });
  await expect(group("Unconfirmed tools")).toContainText("Read a note");
  await expect(group("Unconfirmed tools")).toContainText("you haven't said that you trust it");
  await expect(group("Write and delete tools")).toContainText("Delete a note");
  await expect(group("Write and delete tools")).not.toContainText("Read a note");
  await expect(group("Read-only tools")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(button(page, "Time in Tokyo")).toBeVisible();

  await settings(page, "MCP connectors");
  await show(page, "time");
  page.once("dialog", (dialog) => dialog.accept());
  await button(page, "Delete time").click();
  await expect(page.getByRole("region", { name: "time", exact: true })).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(button(page, "Explain Monty Hall")).toBeVisible();
  await expect(button(page, "Time in Tokyo")).toHaveCount(0);
});

test("a whole server or group is set at once, and a tool can still differ", async ({ page }) => {
  await settings(page, "MCP connectors");
  const form = await adding(page);
  await form.getByLabel("Name").fill("lab");
  await form.getByLabel("Address").fill("http://127.0.0.1:8731/mcp");
  await form.getByRole("checkbox").check();
  await button(page, "Add").click();
  const lab = page.getByRole("region", { name: "lab", exact: true });
  const all = lab.getByLabel("Setting for all tools in lab");
  const reading = lab.getByLabel("Setting for all read-only tools in lab");
  const writing = lab.getByLabel("Setting for all write and delete tools in lab");
  await expect(all).toContainText("Mixed");
  await show(page, "lab");
  await expect(reading).toContainText("Always allow");

  await pick(page, "Setting for all read-only tools in lab", "Needs approval");
  await expect(lab.getByLabel("Setting for Read a note")).toContainText("Needs approval");
  await expect(lab.getByLabel("Setting for Delete a note")).toContainText("Always ask");
  await pick(page, "Setting for all tools in lab", "Blocked");
  await expect(reading).toContainText("Blocked");
  await expect(writing).toContainText("Blocked");
  await expect(lab.getByText("Unreviewed", { exact: true })).toHaveCount(0);

  // Allowing tools that make changes has to be confirmed.
  page.once("dialog", (dialog) => dialog.dismiss());
  await pick(page, "Setting for all write and delete tools in lab", "Always allow");
  await expect(writing).toContainText("Blocked");
  page.once("dialog", (dialog) => {
    expect(dialog.message()).toContain("Delete a note");
    dialog.accept();
  });
  await pick(page, "Setting for all write and delete tools in lab", "Always allow");
  await expect(writing).toContainText("Always allow");
  await lab.getByLabel("Setting for Delete a note").click();
  await page.getByRole("option", { name: "Always ask" }).click();
  await expect(page.getByRole("listbox")).toHaveCount(0);
  await expect(writing).toContainText("Mixed");
  // The other server has the same tools, and its settings stay.
  await show(page, "notes");
  const notes = page.getByRole("region", { name: "notes", exact: true });
  await expect(notes.getByLabel("Setting for Read a note")).toContainText("Always allow");
  await page.keyboard.press("Escape");

  // The setting lets the tool run, and its server still asks its own question.
  await send(page, 'Use lab:print_note {"name": "shopping"}');
  await expect(reply(page)).toContainText("The owner has blocked this tool");
  await settings(page, "MCP connectors");
  await show(page, "lab");
  await pick(page, "Setting for all read-only tools in lab", "Always allow");
  await expect(reading).toContainText("Always allow");
  await page.keyboard.press("Escape");
  await send(page, 'Use lab:print_note {"name": "shopping"}');
  await expect(page.getByText("How should shopping be printed?")).toBeVisible();
  await settings(page, "MCP connectors");
  await show(page, "lab");
  page.once("dialog", (dialog) => dialog.accept());
  await button(page, "Delete lab").click();
  await expect(lab).toHaveCount(0);
});

test("a built-in server can be turned off, deleted and added back", async ({ page }) => {
  await settings(page, "MCP connectors");
  const clock = page.getByRole("region", { name: "clock", exact: true });
  await expect(clock).toContainText("Built-in server");
  await show(page, "clock");
  await clock.getByRole("switch", { name: "Use clock" }).click();
  await expect(clock).toContainText("The assistant can't use its tools");
  await clock.getByRole("switch", { name: "Use clock" }).click();
  await expect(clock.getByLabel("Setting for Tell the time")).toBeVisible();
  page.once("dialog", (dialog) => dialog.accept());
  await button(page, "Delete clock").click();
  await expect(clock).toHaveCount(0);
  await button(page, "Add clock back").click();
  await show(page, "clock");
  await expect(clock.getByLabel("Setting for Tell the time")).toContainText("Always allow");
});

test("a server that isn't there says so", async ({ page }) => {
  await settings(page, "MCP connectors");
  const form = await adding(page);
  await form.getByLabel("Name").fill("gone");
  await form.getByLabel("Address").fill("http://127.0.0.1:9/mcp");
  await button(page, "Add").click();
  await expect(page.getByText("This server isn't answering, or refuses its token.")).toBeVisible();
  await button(page, "Try gone again").click();
  await expect(page.getByText("This server isn't answering, or refuses its token.")).toBeVisible();
  await show(page, "gone");
  page.once("dialog", (dialog) => dialog.accept());
  await button(page, "Delete gone").click();
  await expect(page.getByText("This server isn't answering, or refuses its token.")).toHaveCount(0);
});

test("the owner signs in to a server's account in the browser", async ({ page }) => {
  await settings(page, "MCP connectors");
  const form = await adding(page);
  await form.getByLabel("Name").fill("account");
  await form.getByLabel("Address").fill("http://127.0.0.1:8732/mcp");
  await form.getByRole("checkbox").check();
  await button(page, "Add").click();
  await expect(page.getByText("This server needs you to sign in.")).toBeVisible();
  await button(page, "Sign in to account").click();
  await expect(page.getByRole("status")).toContainText("You're signed in to account.");
  expect(page.url()).not.toContain("code=");
  await page.getByRole("link", { name: "Back to the assistant" }).click();
  await send(page, "Use account:who_am_i {}");
  await expect(reply(page)).toContainText("The tool said: You are the test user.");
  await settings(page, "MCP connectors");
  await show(page, "account");
  page.once("dialog", (dialog) => dialog.accept());
  await button(page, "Delete account").click();
  await expect(page.getByRole("region", { name: "account", exact: true })).toHaveCount(0);
});

test("a tool's picture and data are shown, also after a reload", async ({ page }) => {
  await send(page, "Use draw_notes {}");
  await expect(reply(page)).toContainText("The tool said: (image/png)");
  const picture = page.getByRole("img", { name: "From Draw notes" });
  const width = () => picture.evaluate((img: HTMLImageElement) => img.naturalWidth);
  await expect.poll(width).toBe(200);
  await page.getByText("ran Draw notes", { exact: true }).click();
  await expect(page.getByRole("definition")).toContainText('"shopping": 13');
  await page.reload();
  await expect.poll(width).toBe(200);
});

test("a slow tool shows how far it is", async ({ page }) => {
  await send(page, "Use count_notes {}");
  await expect(page.getByText(/^running Count notes slowly: 1 of \d+, \w+$/)).toBeVisible();
  await expect(page.getByText(/^running Count notes slowly: 2 of \d+, \w+$/)).toBeVisible();
  await expect(reply(page)).toContainText(/The tool said: There are \d+ notes/);
  await expect(page.getByText("ran Count notes slowly", { exact: true })).toBeVisible();
});

test("a server's question is answered in the chat", async ({ page }) => {
  const ask = 'Use print_note {"name": "shopping"}';
  await send(page, ask);
  const question = page.getByRole("form", { name: "notes has a question" });
  await expect(question).toContainText("How should shopping be printed?");
  await expect(button(page, "Allow once")).toHaveCount(0);
  await button(page, "Answer").click();
  // The browser points at the field that is still empty.
  await expect(question.getByLabel("Paper *")).toBeFocused();
  await question.getByLabel("Copies").fill("3");
  await question.getByLabel("Paper *").selectOption("A4");
  await question.getByLabel("Print on both sides").check();
  await button(page, "Answer").click();
  await expect(reply(page)).toContainText("Printed shopping: 3 on A4, both sides.");
  await expect(question).toBeHidden();

  await send(page, ask);
  await question.getByRole("button", { name: "Cancel" }).click();
  await expect(reply(page)).toContainText("The owner's answer was cancel.");

  await send(page, ask);
  await expect(question).toBeVisible();
  await button(page, "Stop generating").click();
  await expect(question).toBeHidden();
});

test("a whole server's setting is what was picked, also after a reload", async ({ page }) => {
  const all = page.getByLabel("Setting for all tools in kept");
  await settings(page, "MCP connectors");
  const form = page.getByRole("form", { name: "Add a server" });
  await form.getByLabel("Name").fill("kept");
  await form.getByLabel("Address").fill("http://127.0.0.1:8731/mcp");
  await button(page, "Add").click();
  for (const setting of ["Needs approval", "Blocked", "Always ask"]) {
    await pick(page, "Setting for all tools in kept", setting);
    await expect(all).toContainText(setting);
    await page.reload();
    await settings(page, "MCP connectors");
    await expect(all).toContainText(setting);
  }
  // Looking at it, and closing the menu, saves nothing.
  const changes: string[] = [];
  page.on("request", (request) => {
    if (request.method() !== "GET") changes.push(request.url());
  });
  await show(page, "kept");
  await all.click();
  await expect(page.getByRole("listbox")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("listbox")).toHaveCount(0);
  await expect(all).toContainText("Always ask");
  expect(changes).toEqual([]);
  // The switch changes only itself.
  const on = page.getByRole("switch", { name: "Use kept" });
  await on.click();
  await expect(all).toHaveCount(0);
  await on.click();
  await expect(all).toContainText("Always ask");
  expect(changes.map((url) => new URL(url).pathname)).toEqual([
    "/api/servers/kept/switch",
    "/api/servers/kept/switch",
  ]);
  page.once("dialog", (dialog) => dialog.accept());
  await button(page, "Delete kept").click();
  await expect(all).toHaveCount(0);
});
