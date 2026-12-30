import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { App } from "./App";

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
