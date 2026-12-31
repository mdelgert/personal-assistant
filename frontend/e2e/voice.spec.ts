import { readFileSync } from "node:fs";
import { expect, type Page, test } from "@playwright/test";
import { account, messageBox, send, settings, signIn } from "./helpers";

// The speech models are fakes, but the browser, the sound and the server are real.
declare global {
  interface Window {
    asked: number;
    first?: MediaStreamTrack;
    microphone?: MediaStreamTrack;
    played: number;
    wanted: unknown;
    read?: string;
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
  const rooms: MediaStreamAudioDestinationNode[] = [];
  navigator.mediaDevices.getUserMedia = async (wanted) => {
    window.asked += 1;
    window.wanted = wanted?.audio;
    const context = new AudioContext();
    const room = context.createMediaStreamDestination();
    window.microphone = room.stream.getAudioTracks()[0];
    rooms.push(room);
    window.say = async (recording) => {
      const bytes = Uint8Array.from(atob(recording), (letter) => letter.charCodeAt(0));
      // Everyone who listens hears it.
      for (const room of rooms) {
        const source = room.context.createBufferSource();
        source.buffer = await room.context.decodeAudioData(bytes.slice().buffer);
        source.connect(room);
        source.start();
      }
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
  await button(page, "Start voice chat").click();
  await expect(panel(page)).toContainText("Listening");
}

test("a spoken question is asked in the chat, and the reply is shown and spoken", async ({
  context,
  page,
}) => {
  // This one goes through the browser's own microphone.
  await context.grantPermissions(["microphone"]);
  await open(page);
  await button(page, "Start voice chat").click();
  await expect(questions(page)).toContainText("Count");
  await expect(reply(page)).toContainText(COUNTED);
  await expect(panel(page)).toContainText("Speaking");
  await button(page, "End voice chat").click();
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
  await button(page, "End voice chat").click();
  const kept = await first.innerText();
  await page.reload();
  await expect(first).toHaveText(kept);
});

test("files in the message box go with what is said, and typed text stays", async ({ page }) => {
  await page.addInitScript(fakeMicrophone);
  await open(page);
  const add = async (name: string, mimeType: string, buffer: Buffer) => {
    const chooser = page.waitForEvent("filechooser");
    await button(page, "Add files").click();
    await (await chooser).setFiles({ name, mimeType, buffer });
  };
  const pixel =
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==";
  await add("notes.md", "text/markdown", Buffer.from("The code is blue."));
  await add("dot.png", "image/png", Buffer.from(pixel, "base64"));
  await add("broken.png", "image/png", Buffer.from("not a picture"));
  await expect(page.getByLabel("Preview broken.png, upload failed")).toBeVisible();
  await messageBox(page).fill("Not yet");
  await start(page);
  const asked = page.waitForRequest("**/api/chat");
  await say(page, "question");
  const { parts } = (await asked).postDataJSON().messages[0];
  expect(parts.map((part: { mediaType?: string }) => part.mediaType ?? "said")).toEqual([
    "said",
    "text/plain",
    "image/png",
  ]);
  await expect(questions(page).getByLabel("File attachment notes.md")).toBeVisible();
  await expect(questions(page).locator("img")).toBeVisible();
  await expect(page.getByRole("button", { name: /^Remove / })).toHaveCount(1);
  await expect(page.getByRole("alert")).toHaveText("This image can't be opened");
  await expect(messageBox(page)).toHaveValue("Not yet");
  await expect(reply(page)).toContainText(COUNTED);

  await say(page, "question");
  await expect(questions(page)).toHaveCount(2);
  await expect(questions(page).last().getByLabel("File attachment notes.md")).toHaveCount(0);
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
  await button(page, "End voice chat").click();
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

test("a lost connection comes back by itself", async ({ page }) => {
  await page.addInitScript(fakeMicrophone);
  await open(page);
  let cut = () => {};
  // Connecting again takes half a second, too short to be sure to see it. So it waits for the test.
  let connectAgain = () => {};
  let mayConnect = Promise.resolve();
  await page.routeWebSocket(/\/api\/voice/, async (socket) => {
    await mayConnect;
    const server = socket.connectToServer();
    cut = () => {
      mayConnect = new Promise((resolve) => {
        connectAgain = resolve;
      });
      server.close();
      socket.close({ code: 1011 });
    };
  });
  await start(page);
  await button(page, "Mute").click();
  cut();
  await expect(panel(page)).toContainText("Connecting");
  connectAgain();
  await expect(panel(page)).toContainText("Muted");
  await button(page, "Unmute").click();
  await say(page, "question");
  await expect(reply(page)).toContainText(COUNTED);

  // While it tries, the owner can give up. That lets go of the microphone.
  cut();
  await expect(panel(page)).toContainText("Connecting");
  await button(page, "End voice chat").click();
  await expect(panel(page)).toBeHidden();
  expect(await page.evaluate(() => window.microphone?.readyState)).toBe("ended");
});

test("the call bar has a waveform that follows both voices, a timer, mute and settings", async ({
  page,
}) => {
  await page.addInitScript(fakeMicrophone);
  await open(page);
  await expect(button(page, "Mute")).toHaveCount(0);
  await expect(panel(page)).toBeHidden();
  await start(page);
  await expect(button(page, "Start voice chat")).toHaveCount(0);
  /** How much of the waveform is drawn. */
  const drawn = () =>
    panel(page)
      .locator("canvas")
      .evaluate((canvas: HTMLCanvasElement) => {
        const { data } = (canvas.getContext("2d") as CanvasRenderingContext2D).getImageData(
          0,
          0,
          canvas.width,
          canvas.height,
        );
        return data.filter((value, index) => index % 4 === 3 && value > 0).length;
      });
  await expect.poll(drawn).toBeGreaterThan(0);
  const silent = await drawn();
  // Typing works during the call, and here only the assistant makes a sound.
  await send(page, "Count");
  await expect(panel(page)).toContainText("Speaking");
  await expect.poll(drawn).toBeGreaterThan(silent);
  await page.keyboard.press("Escape");
  await expect.poll(drawn).toBe(silent);
  await say(page, "question");
  await expect.poll(drawn).toBeGreaterThan(silent * 1.5);
  await expect(panel(page).getByRole("timer")).toHaveText(/^0:[0-5][1-9]$/);

  // One gear, the one under the message box. The call goes on behind it.
  await expect(page.getByRole("button", { name: "Settings" })).toHaveCount(1);
  await expect(panel(page).getByRole("button", { name: "Settings" })).toHaveCount(0);
  await button(page, "Settings").click();
  const hub = page.getByRole("dialog", { name: "Settings" });
  await expect(hub.getByRole("tab")).toHaveCount(6);
  await page.keyboard.press("Escape");
  await expect(hub).toBeHidden();
  await expect(panel(page).getByRole("timer")).toBeVisible();
  // Everything fits on the narrowest phone.
  await page.setViewportSize({ width: 320, height: 640 });
  const bar = await panel(page).boundingBox();
  const end = await button(page, "End voice chat").boundingBox();
  expect((end?.x ?? 0) + (end?.width ?? 0)).toBeLessThan((bar?.x ?? 0) + (bar?.width ?? 0));
  await button(page, "End voice chat").click();
  await expect(panel(page)).toBeHidden();
  await expect(button(page, "Mute")).toHaveCount(0);
});

test("a conversation started elsewhere ends this one, for good", async ({ page, context }) => {
  await context.addInitScript(fakeMicrophone);
  await open(page);
  await start(page);
  const other = await context.newPage();
  await other.goto("/");
  await start(other);
  await expect(page.getByRole("alert")).toHaveText("The voice conversation ended.");
  expect(await page.evaluate(() => window.microphone?.readyState)).toBe("ended");
  await expect(panel(other)).toContainText("Listening");
});

test("Esc stops the speaking, and keeps the reply and the conversation", async ({ page }) => {
  await page.addInitScript(fakeMicrophone);
  await open(page);
  // The shortcut works once the server has said that there is voice.
  await expect(button(page, "Start voice chat")).toBeEnabled();
  await page.keyboard.press("Alt+Shift+KeyV");
  await expect(panel(page)).toContainText("Listening");
  await send(page, "Count");
  await expect(panel(page)).toContainText("Speaking");
  await expect(button(page, "Stop speaking")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(panel(page)).toContainText("Listening");
  await expect(reply(page)).toContainText(COUNTED);
  await page.keyboard.press("Alt+Shift+KeyV");
  await expect(panel(page)).toBeHidden();
});

test("a new chat can start with voice, listening", async ({ page }) => {
  await page.addInitScript(fakeMicrophone);
  // Saved by an earlier version, which had a separate switch for this.
  await page.addInitScript(() =>
    localStorage.setItem("personal-assistant", JSON.stringify({ startMuted: true })),
  );
  await open(page);
  await send(page, "Hello");
  await expect(reply(page)).toContainText("Hello");
  await settings(page, "Voice");
  await page.getByRole("switch", { name: "Start in voice mode" }).click();
  await button(page, "Save").click();
  await page.keyboard.press("Escape");
  await expect(panel(page)).toBeHidden();
  await page.keyboard.press("Alt+Shift+KeyO");
  await expect(panel(page)).toContainText("Listening");
});

/** Turned on in Settings earlier. */
const startInVoice = () =>
  localStorage.setItem("personal-assistant", JSON.stringify({ startWithVoice: true }));

test("loading the page can start with voice, but not on a saved chat", async ({ page }) => {
  await page.addInitScript(fakeMicrophone);
  await open(page);
  await page.reload();
  await expect(button(page, "Start voice chat")).toBeEnabled();
  await page.waitForTimeout(1500);
  expect(await page.evaluate(() => window.asked)).toBe(0);

  await page.evaluate(startInVoice);
  await page.reload();
  await expect(panel(page)).toContainText("Listening");
  await send(page, "Hello");
  await expect(reply(page)).toContainText("Hello");
  await expect(page).toHaveURL(/chat=/);
  await page.reload();
  await expect(reply(page)).toContainText("Hello");
  await expect(button(page, "Start voice chat")).toBeEnabled();
  await page.waitForTimeout(1500);
  expect(await page.evaluate(() => window.asked)).toBe(0);
});

for (const use of ["click", "key"])
  test(`if the browser holds sound back, voice starts at the first ${use}`, async ({
    playwright,
  }) => {
    const browser = await playwright.chromium.launch({ args: [] });
    try {
      const context = await browser.newContext({ baseURL: "http://localhost:8730" });
      await context.addInitScript(fakeMicrophone);
      await context.addInitScript(startInVoice);
      await signIn(await context.newPage());
      const page = await context.newPage();
      await page.goto("/");
      // Playwright's own look at the page counts as a click, so let it try and fail first.
      await page.waitForTimeout(2500);
      await expect(button(page, "Start voice chat")).toBeEnabled();
      expect(await page.evaluate(() => window.asked)).toBe(0);
      await expect(page.getByRole("alert")).toHaveCount(0);
      if (use === "click") await page.getByText("How can I help you today?").click();
      else await page.keyboard.press("h");
      await expect(panel(page)).toContainText("Listening");
      expect(await page.evaluate(() => window.asked)).toBe(1);
    } finally {
      await browser.close();
    }
  });

test("a page in the background waits until it is seen, and one without a microphone stays quiet", async ({
  page,
}) => {
  await page.addInitScript(fakeMicrophone);
  await page.addInitScript(() => {
    Object.defineProperty(document, "hidden", { get: () => !window.read });
  });
  await open(page);
  await page.evaluate(startInVoice);
  await page.reload();
  await expect(button(page, "Start voice chat")).toBeEnabled();
  await page.waitForTimeout(1500);
  expect(await page.evaluate(() => window.asked)).toBe(0);
  await page.evaluate(() => {
    window.read = "seen";
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await expect(panel(page)).toContainText("Listening");

  // What a browser does on a plain http address of another computer.
  await page.addInitScript(() => {
    window.read = "seen";
    Object.defineProperty(navigator, "mediaDevices", { value: undefined });
  });
  await page.reload();
  await expect(button(page, "Start voice chat")).toBeEnabled();
  await page.waitForTimeout(1500);
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("a reply in a voice chat keeps its code and tables", async ({ page }) => {
  await page.addInitScript(fakeMicrophone);
  await open(page);
  await start(page);
  await send(page, "Rich");
  await expect(panel(page)).toContainText("Speaking");
  await expect(reply(page).locator("pre code")).toHaveText('print("hello")\n');
  await expect(reply(page).getByRole("cell", { name: "Lime" })).toBeVisible();
});

test("it says why voice can't be used", async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      throw new DOMException("", "NotAllowedError");
    };
  });
  await open(page);
  await button(page, "Start voice chat").click();
  await expect(page.getByRole("alert")).toContainText("The browser blocked the microphone.");

  await page.route("**/api/voice", (route) =>
    route.fulfill({ json: { available: false, voices: [], default: "" } }),
  );
  await page.reload();
  const start = button(page, "Start voice chat");
  await expect(start).toHaveAttribute("title", /needs its speech models/);
  await expect(start).toBeDisabled();
});

test("voice choices are previewed first, count once saved, and can be restored", async ({
  page,
}) => {
  await page.addInitScript(fakeMicrophone);
  await open(page);
  let socket = page.waitForEvent("websocket");
  await start(page);
  expect((await socket).url()).not.toContain("voice=");
  /** What the page tells the server during the call. */
  const sent: string[] = [];
  (await socket).on("framesent", ({ payload }) => sent.push(payload.toString()));
  const told = () => sent.filter((frame) => frame.includes('"tuning"')).at(-1) ?? "";
  const openSettings = async () => {
    await button(page, "Settings").click();
    await page.getByRole("tab", { name: "Voice" }).click();
  };
  await openSettings();
  const voice = page.getByRole("combobox", { name: "Voice", exact: true });
  const second = page.getByRole("combobox", { name: "Blend with" });
  const pick = async (picker: typeof voice, type: string, name: string) => {
    await picker.fill(type);
    await page.getByRole("option", { name, exact: true }).click();
  };
  await expect(voice).toHaveValue("Heart");
  await voice.fill("siw");
  await expect(page.getByRole("group", { name: "French, female" })).toBeVisible();
  await pick(voice, "emm", "Emma");
  await expect(page.getByLabel("Share of the first voice")).toHaveCount(0);
  await pick(second, "sky", "Sky");
  await page.getByLabel("Share of the first voice").fill("30");
  await expect(page.getByText("30% Emma and 70% Sky")).toBeVisible();
  await page.getByLabel("Speed").fill("1.5");
  await page.getByLabel("Preview text").fill("My own words.");
  const asked = page.waitForRequest("**/api/voice/read");
  await button(page, "Preview").click();
  const chosen = { voice: "bf_emma", second: "af_sky", share: 30, speed: 1.5 };
  expect((await asked).postDataJSON()).toMatchObject({ ...chosen, text: "My own words." });
  await button(page, "Stop preview").click();
  await expect(button(page, "Preview")).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
  expect(told(), "nothing is saved yet").toBe("");

  await button(page, "Save").click();
  await expect(button(page, "Saved")).toBeDisabled();
  await expect.poll(told).toContain("bf_emma");
  await page.reload();
  socket = page.waitForEvent("websocket");
  await start(page);
  const { searchParams } = new URL((await socket).url());
  for (const [name, value] of Object.entries(chosen))
    expect(searchParams.get(name)).toBe(String(value));

  await openSettings();
  await expect(voice).toHaveValue("Emma");
  await expect(second).toHaveValue("Sky");
  await page.evaluate(() => localStorage.setItem("something-else", "kept"));
  await button(page, "Restore defaults").click();
  await button(page, "Restore").click();
  await expect(voice).toHaveValue("Heart");
  await expect(second).toHaveValue("None");
  await expect(page.getByLabel("Speed")).toHaveValue("1");
  await page.keyboard.press("Escape");
  await button(page, "End voice chat").click();
  await page.reload();
  socket = page.waitForEvent("websocket");
  await start(page);
  expect((await socket).url()).not.toContain("voice=");
  expect(await page.evaluate(() => localStorage.getItem("something-else"))).toBe("kept");
});

test("how the microphone listens can be changed during a voice chat", async ({ page }) => {
  await page.addInitScript(fakeMicrophone);
  await open(page);
  const wanted = () => page.evaluate(() => window.wanted);
  const asked = () => page.evaluate(() => window.asked);
  await start(page);
  const all = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };
  expect(await wanted()).toEqual(all);
  await page.evaluate(() => {
    window.first = window.microphone;
  });
  await button(page, "Settings").click();
  await page.getByRole("tab", { name: "Voice" }).click();
  await page.getByRole("switch", { name: "Noise suppression" }).click();
  await page.getByRole("switch", { name: "Automatic gain" }).click();
  await page.getByLabel("Sensitivity").fill("60");
  expect(await asked(), "nothing is saved yet").toBe(1);
  await button(page, "Save").click();
  await expect.poll(asked).toBe(2);
  const changed = { ...all, noiseSuppression: false, autoGainControl: false };
  expect(await wanted()).toEqual(changed);
  await expect.poll(() => page.evaluate(() => window.first?.readyState)).toBe("ended");
  await page.keyboard.press("Escape");
  await say(page, "question");
  await expect(questions(page)).toContainText("Count");
  await button(page, "End voice chat").click();
  expect(await page.evaluate(() => window.microphone?.readyState)).toBe("ended");

  await page.reload();
  const socket = page.waitForEvent("websocket");
  await start(page);
  expect(await wanted()).toEqual(changed);
  expect((await socket).url()).toContain("sensitivity=60");
});

test("the microphone test shows what counts as speech, with choices that aren't saved", async ({
  page,
}) => {
  await page.addInitScript(fakeMicrophone);
  await open(page);
  await start(page);
  await button(page, "Settings").click();
  await page.getByRole("tab", { name: "Voice" }).click();
  const test = page.getByRole("region", { name: "Test your microphone" });
  const heard = test.getByRole("list", { name: "What was heard" }).getByRole("listitem");
  const detected = test.getByRole("status", { name: "Detected" });
  const asked = () => page.evaluate(() => window.asked);
  await button(page, "Start test").click();
  await expect(test.getByText("Read this aloud.")).toBeVisible();
  await expect(panel(page), "the voice chat is over").toHaveCount(0);
  await expect(detected).toHaveText("No speech");
  await say(page, "question");
  await expect(detected).toHaveText("Speech");
  await expect(heard).toHaveText(["Count"]);
  await expect(detected).toHaveText("No speech");

  // Not saved, but it counts here at once.
  await page.getByLabel("Sensitivity").fill("0");
  const level = test.getByRole("meter", { name: "Input level" });
  await say(page, "question");
  await expect.poll(async () => Number(await level.getAttribute("value"))).toBeGreaterThan(50);
  await expect.poll(async () => Number(await level.getAttribute("value"))).toBeLessThan(10);
  await expect(heard).toHaveCount(1);
  const before = await asked();
  await page.getByRole("switch", { name: "Noise suppression" }).click();
  await expect.poll(asked).toBe(before + 1);
  expect(await page.evaluate(() => window.wanted)).toMatchObject({ noiseSuppression: false });

  await button(page, "Record a clip").click();
  await expect.poll(asked).toBe(before + 2);
  expect(await page.evaluate(() => window.wanted)).toEqual({
    echoCancellation: false,
    noiseSuppression: false,
    autoGainControl: false,
  });
  await page.waitForTimeout(1000);
  await button(page, "Stop recording").click();
  expect(await page.evaluate(() => window.microphone?.readyState)).toBe("ended");
  for (const name of ["Play raw", "Play filtered"]) {
    await button(page, name).click();
    await expect(button(page, name)).toBeDisabled();
    await expect(button(page, name)).toBeEnabled();
  }
  await expect(page.getByRole("alert")).toHaveCount(0);

  // Another section hides the test, so it stops listening.
  await page.getByRole("tab", { name: "Models" }).click();
  await page.getByRole("tab", { name: "Voice" }).click();
  await expect(button(page, "Start test")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(questions(page)).toHaveCount(0);
});

test("a reply is read aloud in the chosen voice, until its end or Stop", async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem("personal-assistant", JSON.stringify({ voice: "bf_emma" }));
    window.played = 0;
    const { start } = AudioBufferSourceNode.prototype;
    AudioBufferSourceNode.prototype.start = function (...when) {
      window.played += this.buffer?.duration ?? 0;
      start.apply(this, when);
    };
  });
  await open(page);
  await send(page, "Hi");
  const asked = page.waitForRequest("**/api/voice/read");
  await button(page, "Read aloud").click();
  expect((await asked).postDataJSON()).toMatchObject({ voice: "bf_emma" });
  await expect(button(page, "Stop reading")).toBeVisible();
  await expect(button(page, "Read aloud")).toBeVisible();
  // The fake voice needs a second for each sentence.
  expect(await page.evaluate(() => window.played)).toBeCloseTo(1, 1);

  await send(page, "Count");
  await expect(reply(page)).toContainText(COUNTED);
  await button(page, "Read aloud").last().click();
  await expect.poll(() => page.evaluate(() => window.played)).toBeGreaterThan(5);
  await button(page, "Stop reading").click();
  await expect(button(page, "Stop reading")).toHaveCount(0);
});

test("without speech models, the browser's own voice reads aloud", async ({ page }) => {
  await page.route("**/api/voice", (route) =>
    route.fulfill({ json: { available: false, voices: [], default: "" } }),
  );
  await open(page);
  await send(page, "Rich");
  await expect(button(page, "Read aloud")).toBeDisabled();

  await page.addInitScript(() => {
    window.SpeechSynthesisUtterance = class extends EventTarget {
      constructor(readonly text: string) {
        super();
      }
    } as never;
    speechSynthesis.getVoices = () => [{ localService: true, lang: "en-US" }] as never;
    speechSynthesis.speak = (words) => {
      window.read = words.text;
      setTimeout(() => words.dispatchEvent(new Event("end")), 500);
    };
  });
  await page.reload();
  await button(page, "Read aloud").click();
  await expect(button(page, "Stop reading")).toBeVisible();
  await expect(button(page, "Read aloud")).toBeVisible();
  const read = await page.evaluate(() => window.read);
  expect(read).toMatch(/Bold.*code.*The table is on the screen.*The code is on the screen/s);
  expect(read).not.toMatch(/Lime|print|```|example\.com/);
});

test("another model that listens is downloaded, and used from the next voice chat", async ({
  page,
}) => {
  await page.addInitScript(fakeMicrophone);
  await open(page);
  await settings(page, "Voice");
  const section = page.getByRole("region", { name: "Listening" });
  const listener = section.getByRole("combobox", { name: "Listens with" });
  const pick = async (name: string) => {
    await listener.click();
    await page.getByRole("option", { name }).click();
    await expect(page.getByRole("listbox")).toHaveCount(0);
  };
  await expect(listener).toContainText("Parakeet");
  await expect(section.getByRole("combobox", { name: "Runs on" })).toContainText("CPU");
  await expect(section).toContainText("To use an NVIDIA GPU, run the installer with --gpu.");
  await section.getByRole("combobox", { name: "Runs on" }).click();
  await expect(page.getByRole("option", { name: "GPU" })).toHaveAttribute("aria-disabled", "true");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("listbox")).toHaveCount(0);

  await pick("Whisper small");
  await expect(section).toContainText(/Downloading Whisper small: \d+%/);
  await expect(section).not.toContainText("Downloading");
  await expect(section).toContainText("Nothing is loaded until you talk.");
  await page.keyboard.press("Escape");
  await start(page);
  await button(page, "Settings").click();
  await page.getByRole("tab", { name: "Voice" }).click();
  await expect(section).toContainText("Loaded now: Whisper small on the CPU.");
  await button(page, "Restore defaults").click();
  await button(page, "Restore").click();
  await expect(listener).toContainText("Parakeet");
  await expect(section, "the conversation goes on with the old one").toContainText("Whisper small");
  await page.keyboard.press("Escape");
  await button(page, "End voice chat").click();
});
