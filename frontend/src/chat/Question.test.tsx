import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import type { Question as Asked } from "../api-types";
import { Question } from "./Question";

const asked = { id: "1", call: "c", server: "bank", message: "Tell me", open: true };
const question = (rest: Partial<Asked>): Asked => ({ ...asked, form: null, link: null, ...rest });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function stubServer(response = new Response(null, { status: 204 })) {
  const fetch = vi.fn(async (_: string, __: RequestInit) => response);
  vi.stubGlobal("fetch", fetch);
  return () => JSON.parse(String(fetch.mock.calls.at(-1)?.[1].body));
}

test("each kind of field is sent as the server wants it", () => {
  const sent = stubServer();
  render(
    <Question
      question={question({
        form: {
          type: "object",
          required: ["name", "size"],
          properties: {
            name: { type: "string", title: "Your name" },
            nickname: { type: "string" },
            size: { type: "string", oneOf: [{ const: "s", title: "Small" }] },
            count: { type: "integer", default: 3 },
            price: { type: "number" },
            sure: { type: "boolean" },
            days: { type: "array", items: { anyOf: [{ const: "mon" }, { const: "tue" }] } },
          },
        },
      })}
    />,
  );
  expect(screen.getByText("bank has a question")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Your name *"), { target: { value: "Ada" } });
  fireEvent.change(screen.getByLabelText("size *"), { target: { value: "s" } });
  fireEvent.change(screen.getByLabelText("price"), { target: { value: "1.5" } });
  fireEvent.click(screen.getByLabelText("tue"));
  fireEvent.click(screen.getByRole("button", { name: "Answer" }));
  expect(sent()).toEqual({
    action: "accept",
    content: { name: "Ada", size: "s", count: 3, price: 1.5, sure: false, days: ["tue"] },
  });
});

test("a link shows its whole address and is opened only by a click", () => {
  const sent = stubServer();
  const open = vi.fn();
  vi.stubGlobal("open", open);
  const link = "https://bank.example/pay?to=someone&amount=100";
  render(<Question question={question({ link })} />);
  const shown = screen.getByRole("link", { name: link });
  expect(shown.getAttribute("href")).toBe(link);
  expect(shown.getAttribute("rel")).toContain("noopener");
  fireEvent.click(screen.getByRole("button", { name: "Decline" }));
  expect(sent()).toEqual({ action: "decline" });
  expect(open).not.toHaveBeenCalled();
});

test("an answer the server refuses can be corrected", async () => {
  stubServer(new Response('{"detail": "This question has closed"}', { status: 409 }));
  render(<Question question={question({})} />);
  fireEvent.click(screen.getByRole("button", { name: "Answer" }));
  expect((await screen.findByRole("alert")).textContent).toBe("This question has closed");
  expect(screen.getByRole("button", { name: "Answer" })).toHaveProperty("disabled", false);
});
