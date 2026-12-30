import { expect, test } from "@playwright/test";
import { send, signIn } from "./helpers";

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
  await expect(page.getByRole("button", { name: "Send" })).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(elsewhere).toEqual([]);
  expect(problems).toEqual([]);
});

test("sign-in lasts through a reload and ends at sign-out", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Password").fill("not the password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toHaveText("Wrong password");
  await signIn(page);
  await page.reload();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByLabel("Password")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Password")).toBeVisible();
});

test("About shows the version", async ({ page }) => {
  await page.goto("/");
  await page.getByText("About", { exact: true }).click();
  await expect(page.getByText(/^Version \d+\.\d+\.\d+, commit/)).toBeVisible();
  await expect(page.getByRole("link", { name: "Third-party notices" })).toHaveAttribute(
    "href",
    "/third-party-notices.txt",
  );
});
