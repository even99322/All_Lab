import { expect, it } from "vitest";
import { isLoopbackHost } from "./previewHost";
it.each(["localhost", "127.0.0.1", "::1", "[::1]"])(
  "allows loopback %s",
  (host) => {
    expect(isLoopbackHost(host)).toBe(true);
  },
);
it.each([
  "qel.example.org",
  "localhost.example.org",
  "127.0.0.1.example.org",
  "192.168.1.3",
  "",
])("rejects non-loopback %s", (host) => {
  expect(isLoopbackHost(host)).toBe(false);
});
