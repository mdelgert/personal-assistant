import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { App } from "./App";

test("shows the empty thread", async () => {
  render(<App />);
  expect(await screen.findByText("Chat isn't built yet.")).toBeTruthy();
});
