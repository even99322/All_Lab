import "@testing-library/jest-dom/vitest";
import { expect } from "vitest";
import * as matchers from "@testing-library/jest-dom/matchers";

expect.extend(matchers);

// jsdom has no layout or scrolling; route changes call window.scrollTo
// (see routes/ScrollToTop). A no-op keeps test output clean; tests that care
// spy on it.
if (typeof window !== "undefined")
  Object.defineProperty(window, "scrollTo", {
    configurable: true,
    writable: true,
    value: () => {},
  });
