import { useReducer } from "react";
import { render, fireEvent, cleanup } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

// The 3D scene is irrelevant here; the projected key layer and ring are DOM.
vi.mock("@react-three/fiber", () => ({
  Canvas: () => null,
  useFrame: () => {},
  useThree: () => ({}),
}));

import { GS200Model } from "./GS200Model";
import { dcReducer, initialDc, type DcState } from "./state";

function Harness({ lesson, start }: { lesson: number; start: DcState }) {
  const [state, dispatch] = useReducer(dcReducer, start);
  return (
    <GS200Model
      state={state}
      dispatch={dispatch}
      lesson={lesson}
      front
      zh={false}
      light={false}
    />
  );
}
beforeEach(() => {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: query.includes("reduced-motion"),
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
const guided = (c: HTMLElement) =>
  c.querySelector<HTMLElement>(".gs200-key.is-guided")?.dataset.panelKey;

it("keeps pointing at RANGE ▲ for every press needed to reach 200 mA", () => {
  const start = { ...initialDc, power: true, limit: 30, range: 1 } as DcState;
  const { container } = render(<Harness lesson={2} start={start} />);
  for (let i = 0; i < 3; i++) {
    expect(guided(container)).toBe("range-up");
    fireEvent.click(container.querySelector('[data-panel-key="range-up"]')!);
  }
  expect(
    container.querySelector("[data-testid=dc-readout]")?.textContent,
  ).toContain("000.000 mA");
  expect(guided(container)).toBeUndefined();
});

it("points at RANGE ▲ only for the presses still missing", () => {
  const start = { ...initialDc, power: true, limit: 30, range: 100 } as DcState;
  const { container } = render(<Harness lesson={2} start={start} />);
  expect(guided(container)).toBe("range-up");
  fireEvent.click(container.querySelector('[data-panel-key="range-up"]')!);
  expect(guided(container)).toBeUndefined();
});
