import { expect, type Page } from "@playwright/test";

export const PASSWORD = "browser test password";

export async function signIn(page: Page) {
  await page.goto("/");
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("button", { name: "Account", exact: true })).toBeVisible();
}

export const messageBox = (page: Page) =>
  page.getByRole("textbox", { name: "Message", exact: true });

export async function account(page: Page, item: string) {
  await page.getByRole("button", { name: "Account", exact: true }).click();
  await page.getByRole("menuitem", { name: item }).click();
}

export async function settings(page: Page, section: string) {
  await account(page, "Settings");
  await page.getByRole("tab", { name: section }).click();
}

export async function send(page: Page, text: string) {
  await messageBox(page).fill(text);
  // While a reply is still ending, Stop is in its place and Enter does nothing.
  await expect(page.getByRole("button", { name: "Send message" })).toBeVisible();
  await messageBox(page).press("Enter");
}
