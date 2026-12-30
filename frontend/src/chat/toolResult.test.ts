import { expect, test } from "vitest";
import { splitResult } from "./toolResult";

const picture = { kind: "binary", media_type: "image/png", data: "_-8=" };

test("pictures are separated from the rest of a result", () => {
  expect(splitResult([picture, "a caption", { count: 2 }])).toEqual({
    pictures: ["data:image/png;base64,/+8="],
    rest: ["a caption", { count: 2 }],
  });
  expect(splitResult(picture)).toEqual({ pictures: ["data:image/png;base64,/+8="], rest: [] });
});

test("everything else stays as it was", () => {
  for (const result of ["text", { a: 1 }, null, 0, [1, 2], [], { ...picture, media_type: "x/y" }])
    expect(splitResult(result)).toEqual({ pictures: [], rest: [result] });
});
