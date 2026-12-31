import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { About, AboutForOwner } from "./About";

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

test("in Settings it also says which database is used", async () => {
  const answers: Record<string, unknown> = {
    health: { version: "v1", commit: "3dd0c9d" },
    storage: { database: "PostgreSQL" },
  };
  const fetched = vi.fn(async (path: string) =>
    Response.json(answers[path.split("/").at(-1) ?? ""]),
  );
  vi.stubGlobal("fetch", fetched);
  const { unmount } = render(<AboutForOwner />);
  expect(await screen.findByText("Database: PostgreSQL")).toBeDefined();
  expect(screen.getByRole("link", { name: "How to change it" })).toBeDefined();
  unmount();

  // The sign-in page has the other one, and doesn't even ask.
  fetched.mockClear();
  render(<About />);
  await screen.findByText(/^Version/);
  expect(fetched.mock.calls.map(([path]) => path)).toEqual(["/api/health"]);
});
