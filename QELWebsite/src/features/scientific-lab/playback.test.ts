import { it, expect } from "vitest";
import { advancePlayback } from "./playback";
it("converts wall milliseconds to display seconds without touching physical rates", () => {
  expect(advancePlayback(0, 100, 1, 10)).toBe(0.01);
  expect(advancePlayback(0, 100, 2, 20)).toBe(0.01);
});
it("frame partitioning converges for equivalent displayed elapsed time", () => {
  let a = 0,
    b = 0;
  for (let i = 0; i < 10; i++) a = advancePlayback(a, 10, 1, 10);
  for (let i = 0; i < 5; i++) b = advancePlayback(b, 20, 1, 10);
  expect(a).toBeCloseTo(b, 15);
});
it("pause and end hold exactly, and a long hidden-frame interval is bounded", () => {
  expect(advancePlayback(0.4, 0, 1, 10)).toBe(0.4);
  expect(advancePlayback(1, 16, 1, 10)).toBe(1);
  expect(advancePlayback(0, 60000, 1, 10)).toBe(0.01);
});
it.each([
  [-1, 0, 1, 10],
  [0, NaN, 1, 10],
])("rejects invalid display-only input: %s", (...p) => {
  expect(() => advancePlayback(p[0]!, p[1]!, p[2]!, p[3]!)).toThrow();
});
