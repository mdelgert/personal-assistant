import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "./App";

// An open page keeps asking the server for its version.
afterEach(cleanup);

function answer(status: number, detail = "") {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(status === 204 ? null : JSON.stringify({ detail }), { status })),
  );
}

test("asks a visitor to sign in", async () => {
  answer(401);
  render(<App />);
  expect(await screen.findByLabelText("Password")).toBeTruthy();
});

test("offers to try again when the server fails", async () => {
  answer(500);
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toContain("Server error 500");
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});

test.each([
  ["staging", "/icon-staging.svg"],
  ["production", "/icon.svg"],
])("%s has its own look", async (environment, icon) => {
  document.head.innerHTML = '<link rel="icon" href="/icon.svg">';
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) =>
      path === "/api/health"
        ? Response.json({ environment, version: "v2026.12.30.1", commit: "abcdef0", sign_in: true })
        : new Response(JSON.stringify({ detail: "" }), { status: 401 }),
    ),
  );
  const { unmount } = render(<App />);
  await screen.findByLabelText("Password");
  await vi.waitFor(() => expect(document.querySelector("link")?.getAttribute("href")).toBe(icon));
  expect(screen.queryByText("No sign-in (dev mode)")).toBeNull();
  expect(screen.queryByText(/staging/i)).toBeNull();
  unmount();
});

test("a page from before an update offers to reload", async () => {
  let commit = "abcdef0";
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) =>
      path === "/api/health"
        ? Response.json({ environment: "production", version: "v1", commit, sign_in: true })
        : new Response(JSON.stringify({ detail: "" }), { status: 401 }),
    ),
  );
  const { unmount } = render(<App />);
  await screen.findByLabelText("Password");
  const look = () => document.dispatchEvent(new Event("visibilitychange"));
  const asked = () => vi.mocked(fetch).mock.calls.filter(([path]) => path === "/api/health").length;
  look();
  await vi.waitFor(() => expect(asked()).toBe(2));
  expect(screen.queryByRole("button", { name: "Reload" })).toBeNull();
  commit = "1234567";
  look();
  expect(await screen.findByRole("button", { name: "Reload" })).toBeTruthy();
  unmount();
});
