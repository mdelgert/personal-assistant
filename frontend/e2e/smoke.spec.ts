import { expect, test } from "@playwright/test";
import { account, messageBox, send, settings, signIn } from "./helpers";

test("the page works and contacts no other site", async ({ page, baseURL }) => {
  const elsewhere: string[] = [];
  const problems: string[] = [];
  page.on("request", (request) => {
    if (!request.url().startsWith(`${baseURL}/`)) elsewhere.push(request.url());
  });
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => {
    if (message.text().includes("Content Security Policy")) problems.push(message.text());
  });
  await signIn(page);
  await send(page, "Rich");
  await expect(page.getByRole("table")).toBeVisible();
  // Menus and dialogs add styles of their own, which the security policy could block.
  await page.getByRole("combobox").click();
  await page.keyboard.press("Escape");
  for (const menu of ["Thread actions", "Thread options", "More actions"]) {
    await page.getByRole("button", { name: menu }).last().click();
    await expect(page.getByRole("menu")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("menu")).toHaveCount(0);
  }
  await settings(page, "About");
  await expect(page.getByRole("dialog")).toContainText("Version");
  await page.waitForLoadState("networkidle");
  expect(elsewhere).toEqual([]);
  expect(problems).toEqual([]);
});

test("the API docs need sign-in, and contact no other site", async ({ page, baseURL }) => {
  expect((await page.goto("/api/docs"))?.status()).toBe(401);
  await signIn(page);
  await settings(page, "About");
  await expect(page.getByRole("link", { name: "API documentation" })).toHaveAttribute(
    "href",
    "/api/docs",
  );
  const elsewhere: string[] = [];
  const problems: string[] = [];
  page.on("request", (request) => {
    if (!/^(data|blob):/.test(request.url()) && !request.url().startsWith(`${baseURL}/`))
      elsewhere.push(request.url());
  });
  page.on("pageerror", (error) => problems.push(error.message));
  await page.goto("/api/docs");
  await page.getByText("/api/health", { exact: true }).click();
  await page.getByRole("button", { name: "Try it out" }).click();
  await page.getByRole("button", { name: "Execute" }).click();
  await expect(page.getByText("Response body")).toBeVisible();
  expect(elsewhere).toEqual([]);
  expect(problems).toEqual([]);
});

test("the page can be installed as an app", async ({ page, request }) => {
  await page.goto("/");
  // This reads the manifest as the browser does, so the security policy must allow it.
  const browser = await page.context().newCDPSession(page);
  const { url, errors } = await browser.send("Page.getAppManifest");
  expect(errors).toEqual([]);
  const { icons } = await (await request.get(url)).json();
  for (const { src } of icons)
    expect((await request.get(src)).headers()["content-type"]).toBe("image/png");
});

test("sign-in lasts through a reload and ends at sign-out", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Password").fill("not the password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toHaveText("Wrong password");
  await signIn(page);
  await page.reload();
  await page.getByRole("button", { name: "Account", exact: true }).click();
  await expect(page.getByRole("menuitem")).toHaveText(["Settings", "Sign out"]);
  await page.keyboard.press("Escape");
  await account(page, "Sign out");
  await expect(page.getByLabel("Password")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Password")).toBeVisible();
});

test("About shows the version", async ({ page }) => {
  await page.goto("/");
  await page.getByText("About", { exact: true }).click();
  await expect(page.getByText("Version dev (unknown)")).toBeVisible();
  await expect(page.getByRole("link", { name: "Third-party notices" })).toHaveAttribute(
    "href",
    "/third-party-notices.txt",
  );
});

test("without a password there is no sign-in, and a reply can be followed up", async ({ page }) => {
  await page.goto("http://localhost:8733/");
  await expect(messageBox(page)).toBeVisible();
  await expect(page.getByText("No sign-in (dev mode)", { exact: true })).toBeVisible();
  await send(page, "Hello");
  await expect(page.locator("[data-reply]")).toContainText("You said: Hello");
  // Only here, because a reply in any chat cancels them, and no other test uses this server.
  await page.getByRole("button", { name: "Tell me more" }).click();
  await expect(page.locator("[data-reply]").last()).toHaveText("You said: Hello / Tell me more");
  await page.getByRole("button", { name: "Account", exact: true }).click();
  await expect(page.getByRole("menuitem")).toHaveText(["Settings"]);
});
