import { expect, test } from "@playwright/test";

test("the page works and contacts no other site", async ({ page, baseURL }) => {
  const elsewhere: string[] = [];
  const errors: string[] = [];
  page.on("request", (request) => {
    if (!request.url().startsWith(`${baseURL}/`)) elsewhere.push(request.url());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(page.getByText("Chat isn't built yet.")).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(elsewhere).toEqual([]);
  expect(errors).toEqual([]);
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
