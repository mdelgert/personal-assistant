// The browser's part of scripts/test-external.sh.
//   node external.mjs first|restarted|restored
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { chromium } from "@playwright/test";

const APP = "http://localhost:8740";
const phase = process.argv[2];
const browser = await chromium.launch();
const context = await browser.newContext(
  phase === "first" ? {} : { storageState: "/state/browser.json" },
);
const page = await context.newPage();
page.setDefaultTimeout(120_000);
const ok = (text) => console.log(`ok    ${text}`);
const button = (name) => page.getByRole("button", { name, exact: true });

async function api(path, data) {
  const url = `${APP}/api/${path}`;
  const answer = await (data
    ? context.request.put(url, { data, headers: { Origin: APP } })
    : context.request.get(url));
  assert(answer.ok(), `${path}: ${answer.status()}`);
  return answer.status() === 204 ? null : answer.json();
}

/** Everything the owner would miss. */
async function everything() {
  const chats = await api("chats");
  const messages = {};
  const approvals = {};
  for (const { id } of chats) {
    messages[id] = await api(`chats/${id}`);
    approvals[id] = await api(`chats/${id}/approvals`);
  }
  // The app asks its servers for their tools after it starts.
  let tools = [];
  for (let tries = 0; tries < 60 && tools.length === 0; tries++) {
    tools = await api("tools");
    if (tools.length === 0) await page.waitForTimeout(500);
  }
  return {
    chats,
    messages,
    approvals,
    tools,
    instructions: await api("instructions"),
    providers: await api("providers"),
    starters: await api("starters"),
  };
}

const box = page.getByRole("textbox", { name: "Message", exact: true });
const replies = page.locator("[data-reply]");
const answered = button("Regenerate response");
async function ask(text, expected) {
  const before = await replies.count();
  await box.fill(text);
  await box.press("Enter");
  await replies.nth(before).filter({ hasText: expected }).waitFor();
  await answered.last().waitFor();
  ok(`the model answered: ${text}`);
}

async function newChat() {
  await button("New thread").click();
  await replies.first().waitFor({ state: "detached" });
}

if (phase === "first") {
  assert.equal((await context.request.get(`${APP}/api/chats`)).status(), 401);
  ok("strangers are refused");
  await page.goto(APP);
  await page.getByLabel("Password").fill("external test password");
  await button("Sign in").click();
  await box.waitFor();
  ok("signed in");

  await ask("What is the capital of France? Answer in one word.", /paris/i);
  await button("Good response").click();
  ok("rated the reply");
  await newChat();
  await ask('Read my note named "shopping". What does it say?', /milk/i);
  await page.getByText("ran Read a note").first().waitFor();
  ok("used a tool");

  const tool = (await api("tools")).find(({ name }) => name === "save_note");
  const { server, name, fingerprint, setting } = tool;
  assert.notEqual(setting, "blocked");
  await api("tools", [{ server, name, fingerprint, was: setting, setting: "blocked" }]);
  const { text } = await api("instructions");
  await api("instructions", { text: `${text}\nThe owner likes short answers. Ünïcode: 日本 🎉` });
  ok("changed a tool's permission and the instructions");

  await newChat();
  await box.fill('Delete my note named "garage" with the tool. I am sure.');
  await box.press("Enter");
  await button("Allow once").waitFor();
  ok("a tool that deletes asks first");
} else {
  const expected = JSON.parse(readFileSync("/state/expected.json", "utf8"));
  await page.goto(APP);
  await box.waitFor();
  ok("still signed in");
  assert.deepEqual(await everything(), expected);
  ok(`all ${expected.chats.length} chats, their messages and ratings are the same`);
  ok(`the ${expected.tools.length} tool permissions, instructions and model services are the same`);
  const { title } = expected.chats.find(({ id }) =>
    /shopping/.test(JSON.stringify(expected.messages[id].messages[0])),
  );
  await button(title).first().click();
  await replies.first().filter({ hasText: /milk/i }).waitFor();
  ok("an old chat opens in the page");
  await ask("What did I ask you to read? Answer in one sentence.", /shopping/i);
  if (phase === "restarted") {
    const [waiting] = expected.chats.filter(({ id }) => expected.approvals[id].length > 0);
    await button(waiting.title).first().click();
    await button("Allow once").click();
    await page.getByText("ran Delete a note").first().waitFor();
    await answered.last().waitFor();
    ok("the question from before is still there, and Allow once ran the tool");
  }
}
if (phase !== "restored") writeFileSync("/state/expected.json", JSON.stringify(await everything()));
await context.storageState({ path: "/state/browser.json" });
await browser.close();
