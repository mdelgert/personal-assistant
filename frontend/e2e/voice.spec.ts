import { readFileSync } from "node:fs";
import { expect, type Page, test } from "@playwright/test";
import { account, messageBox, send, signIn } from "./helpers";

// The speech models are fakes, but the browser, the sound and the server are real.
declare global {
  interface Window {
    asked: number;
    microphone?: MediaStreamTrack;
    silenced: number;
    say(recording: string): Promise<void>;
  }
}

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const panel = (page: Page) => page.getByRole("region", { name: "Voice conversation" });
const say = (page: Page, name: string) =>
  page.evaluate(
    (recording) => window.say(recording),
    readFileSync(`../backend/tests/recordings/${name}.wav`, "base64"),
  );

const reply = (page: Page) => page.locator("[data-reply]").last();
const questions = (page: Page) => page.locator("[data-role=user]");
const COUNTED = "This is sentence number ten.";

/** A microphone that hears what the test plays into it. */
function fakeMicrophone() {
  window.asked = 0;
  window.silenced = 0;
  navigator.mediaDevices.getUserMedia = async () => {
    window.asked += 1;
    const context = new AudioContext();
    const room = context.createMediaStreamDestination();
    window.microphone = room.stream.getAudioTracks()[0];
    window.say = async (recording) => {
      const bytes = Uint8Array.from(atob(recording), (letter) => letter.charCodeAt(0));
      const source = context.createBufferSource();
      source.buffer = await context.decodeAudioData(bytes.buffer);
      source.connect(room);
      source.start();
    };
    return room.stream;
  };
  const { stop } = AudioBufferSourceNode.prototype;
  AudioBufferSourceNode.prototype.stop = function (...when) {
    window.silenced += 1;
    stop.apply(this, when);
  };
}

async function open(page: Page) {
  await signIn(page);
  await expect(messageBox(page)).toBeVisible();
}

async function start(page: Page) {
  await button(page, "Start voice conversation").click();
  await expect(panel(page)).toContainText("Listening");
}

test("a spoken question is asked in the chat, and the reply is shown and spoken", async ({
  context,
  page,
}) => {
  // This one goes through the browser's own microphone.
  await context.grantPermissions(["microphone"]);
  await open(page);
  await button(page, "Start voice conversation").click();
  await expect(questions(page)).toContainText("Count");
  await expect(reply(page)).toContainText(COUNTED);
  await expect(panel(page)).toContainText("Speaking");
  await button(page, "End voice conversation").click();
  await expect(panel(page)).toBeHidden();
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("talking over a reply silences it and keeps only what was heard", async ({ page }) => {
  await page.addInitScript(fakeMicrophone);
  await open(page);
  await start(page);
  await say(page, "question");
  await expect(reply(page)).toContainText(COUNTED);
  await expect(panel(page)).toContainText("Speaking");
  expect(await page.evaluate(() => window.silenced)).toBe(0);

  await say(page, "stop");
  await expect(questions(page)).toHaveCount(2);
  expect(await page.evaluate(() => window.silenced)).toBeGreaterThan(0);
  const first = page.locator("[data-reply]").first();
  await expect(first).toContainText("This is sentence");
  await expect(first).not.toContainText(COUNTED);
  await button(page, "End voice conversation").click();
  const kept = await first.innerText();
  await page.reload();
  await expect(first).toHaveText(kept);
});

test("the microphone is used only between the two presses, and not while muted", async ({
  page,
}) => {
  await page.addInitScript(fakeMicrophone);
  const track = () => page.evaluate(() => window.microphone?.readyState);
  await open(page);
  expect(await page.evaluate(() => window.asked)).toBe(0);
  await start(page);
  expect(await track()).toBe("live");
  await button(page, "Mute").click();
  await expect(panel(page)).toContainText("Muted");
  await say(page, "question");
  await page.waitForTimeout(4000);
  await expect(questions(page)).toHaveCount(0);
  await button(page, "End voice conversation").click();
  expect(await track()).toBe("ended");

  await start(page);
  expect(await track()).toBe("live");
  await account(page, "Sign out");
  await expect(page.getByLabel("Password")).toBeVisible();
  expect(await track()).toBe("ended");
});

test("a tool that needs approval is answered on the screen", async ({ page }) => {
  await page.addInitScript(fakeMicrophone);
  await open(page);
  await start(page);
  await send(page, 'Use delete_note {"name": "nothing"}');
  await expect(button(page, "Allow once")).toBeVisible();
  await expect(panel(page)).toContainText("Speaking");
  await button(page, "Deny").click();
  await expect(reply(page)).toContainText("The tool said:");
  await expect(panel(page)).toBeVisible();
});

test("a lost connection says so and lets go of the microphone", async ({ page }) => {
  await page.addInitScript(fakeMicrophone);
  await open(page);
  let cut = () => {};
  await page.routeWebSocket(/\/api\/voice/, (socket) => {
    const server = socket.connectToServer();
    cut = () => {
      server.close();
      socket.close({ code: 1011 });
    };
  });
  await start(page);
  cut();
  await expect(page.getByRole("alert")).toHaveText("The voice conversation ended.");
  expect(await page.evaluate(() => window.microphone?.readyState)).toBe("ended");
  await expect(button(page, "Start voice conversation")).toBeEnabled();
});

test("it says why voice can't be used", async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      throw new DOMException("", "NotAllowedError");
    };
  });
  await open(page);
  await button(page, "Start voice conversation").click();
  await expect(page.getByRole("alert")).toContainText("The browser blocked the microphone.");

  await page.route("**/api/voice", (route) =>
    route.fulfill({ json: { available: false, voices: [], default: "" } }),
  );
  await page.reload();
  const start = button(page, "Start voice conversation");
  await expect(start).toHaveAttribute("title", /needs its speech models/);
  await expect(start).toBeDisabled();
});

test("the voice chosen in Settings is previewed, remembered and used", async ({ page }) => {
  await page.addInitScript(fakeMicrophone);
  await open(page);
  await account(page, "Settings");
  const picker = page.getByRole("combobox", { name: "Voice" });
  await expect(picker).toHaveValue("Heart");
  await picker.fill("emm");
  await page.getByRole("option", { name: "Emma" }).click();
  const heard = page.waitForResponse("**/api/voice/preview/bf_emma");
  await button(page, "Preview").click();
  expect((await heard).headers()["content-type"]).toBe("audio/wav");
  await expect(button(page, "Preview")).toBeEnabled();
  await expect(page.getByRole("alert")).toHaveCount(0);

  await page.reload();
  await account(page, "Settings");
  await expect(picker).toHaveValue("Emma");
  await page.keyboard.press("Escape");
  const socket = page.waitForEvent("websocket");
  await start(page);
  expect((await socket).url()).toContain("voice=bf_emma");
});
