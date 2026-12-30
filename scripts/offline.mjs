// The browser's part of scripts/test-offline.sh.
//   node offline.mjs first|again
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { chromium } from "@playwright/test";

const APP = "http://localhost:8711";
const SAVED = "/state/browser.json";
const again = process.argv[2] === "again";
const recording = readFileSync("/work/backend/tests/recordings/question.wav", "base64");

const browser = await chromium.launch();
const context = await browser.newContext(again ? { storageState: SAVED } : {});
const page = await context.newPage();
page.setDefaultTimeout(120_000);
const elsewhere = [];
const note = (url) => {
  if (!/^(blob|data):/.test(url) && new URL(url).host !== new URL(APP).host) elsewhere.push(url);
};
page.on("request", (request) => note(request.url()));
page.on("websocket", (socket) => note(socket.url()));
await page.addInitScript(() => {
  navigator.mediaDevices.getUserMedia = async () => {
    const context = new AudioContext();
    const room = context.createMediaStreamDestination();
    window.say = async (recording) => {
      const bytes = Uint8Array.from(atob(recording), (letter) => letter.charCodeAt(0));
      const source = context.createBufferSource();
      source.buffer = await context.decodeAudioData(bytes.buffer);
      source.connect(room);
      source.start();
    };
    return room.stream;
  };
});

const box = page.getByRole("textbox", { name: "Message", exact: true });
const replies = page.locator("[data-reply]");
const answered = page.getByRole("button", { name: "Regenerate response" });
async function ask(text, expected) {
  const before = await replies.count();
  await box.fill(text);
  await box.press("Enter");
  await replies.nth(before).filter({ hasText: expected }).waitFor();
  await answered.last().waitFor();
  console.log(`ok    asked: ${text}`);
}

await page.goto(APP);
if (again) {
  await box.waitFor();
  console.log("ok    still signed in after a restart");
  await page.getByRole("button", { name: /^Read my note named/ }).first().click();
  await replies.first().filter({ hasText: /milk/i }).waitFor();
  console.log("ok    the chat is still there");
  await ask("What is the capital of France? Answer in one word.", /paris/i);
} else {
  await page.getByLabel("Password").fill("no internet here");
  await page.getByRole("button", { name: "Sign in" }).click();
  await box.waitFor();
  console.log("ok    signed in");
  await ask('Read my note named "shopping". What does it say?', /milk/i);
  await page.getByText("ran Read a note").first().waitFor();
  console.log("ok    used a local tool");
  await page.getByRole("button", { name: "New thread" }).click();
  await page.getByRole("button", { name: "Start voice conversation" }).click();
  const voice = page.getByRole("region", { name: "Voice conversation" });
  await voice.getByText("Listening", { exact: true }).waitFor();
  await page.evaluate((sound) => window.say(sound), recording);
  await page.locator("[data-role=user]").filter({ hasText: /shopping list/i }).waitFor();
  await voice.getByText("Speaking", { exact: true }).waitFor();
  console.log("ok    heard a question and spoke the reply");
}
await context.storageState({ path: SAVED });
await browser.close();
assert.deepEqual(elsewhere, [], "the page contacted another address");
