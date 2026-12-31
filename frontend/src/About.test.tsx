import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { About } from "./About";

test.each([
  ["v2026.12.30.6", "Version v2026.12.30.6 (3dd0c9d)"],
  ["v2026.12.30.5 + 14 commits (3dd0c9d)", "Version v2026.12.30.5 + 14 commits (3dd0c9d)"],
])("About shows %s first and the commit once", async (version, shown) => {
  const health = { version, commit: "3dd0c9dd072e572a085b3d7010c0289e6b55be87" };
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json(health)),
  );
  const { unmount } = render(<About />);
  const text = await screen.findByText(/^Version/);
  expect(text.parentElement?.textContent).toBe(shown);
  unmount();
});
