import { cleanup, fireEvent, screen } from "@testing-library/react";
import { afterEach, it, expect, vi } from "vitest";
import { renderAt } from "../../test/render";
import { CpaExperience } from "./CpaExperience";
import { calculateCpa, INITIAL, PRESETS } from "./state";
afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.restoreAllMocks();
});
it("six presets share immutable current/scan/visualization revisions; ideal CPA has zero outgoing fields", () => {
  for (const p of Object.values(PRESETS)) {
    const s = calculateCpa({ ...p, revision: 17 });
    expect(s.result.configRevision).toBe(17);
    expect(s.scan.points).toHaveLength(801);
    expect(s.scan.points.every((p) => p.result.configRevision === 17)).toBe(
      true,
    );
    expect(s.visualization.physics).toBe(s.result);
  }
  expect(calculateCpa(INITIAL).result.outgoingAmplitudes).toEqual([
    { re: 0, im: 0 },
    { re: 0, im: 0 },
  ]);
});
it("fallback retains full calculations and changes presets and spectrum without WebGL", () => {
  renderAt("/research", <CpaExperience />);
  expect(screen.getByText("物理計算仍可使用。")).toBeVisible();
  expect(document.querySelector("[data-cpa-absorption]")).toHaveTextContent(
    "100.00",
  );
  fireEvent.change(screen.getByRole("combobox"), {
    target: { value: "opposite" },
  });
  expect(document.querySelector("[data-cpa-absorption]")).toHaveTextContent(
    "0.00",
  );
  fireEvent.click(screen.getByRole("button", { name: "埠輸出" }));
  expect(document.querySelector('[data-curve="port1"]')).not.toBeNull();
  expect(document.querySelector('[data-curve="total"]')).not.toBeNull();
  expect(
    document.querySelectorAll('[data-revision="1"]').length,
  ).toBeGreaterThanOrEqual(5);
});
it("camera and visual pause do not alter model transaction, invalid parameter never replaces valid state", () => {
  renderAt("/research", <CpaExperience />);
  const r = () =>
    document.querySelector("#cpa-experience")!.getAttribute("data-revision");
  fireEvent.click(screen.getByRole("button", { name: "重設相機" }));
  expect(r()).toBe("0");
  fireEvent.click(screen.getByRole("button", { name: "暫停波動" }));
  expect(r()).toBe("0");
  fireEvent.change(screen.getByLabelText("Internal loss / 內部損耗"), {
    target: { value: "-1" },
  });
  expect(screen.getByRole("alert")).toBeVisible();
  expect(r()).toBe("0");
  fireEvent.change(
    screen.getByRole("slider", { name: "Relative phase / 相對相位 slider" }),
    { target: { value: "90" } },
  );
  expect(r()).toBe("1");
  expect(document.querySelector("[data-cpa-absorption]")).toHaveTextContent(
    "50.00",
  );
});
it("English theory and light/system palette remain integrated", () => {
  localStorage.setItem("qel-language", "en");
  renderAt("/research", <CpaExperience />);
  expect(
    screen.getByRole("heading", { name: "When waves agree." }),
  ).toBeVisible();
  expect(
    screen.getByRole("heading", { name: "The model behind the scene." }),
  ).toBeVisible();
  expect(screen.getByRole("link", { name: /Chong/ })).toHaveAttribute(
    "href",
    "https://doi.org/10.1103/PhysRevLett.105.053901",
  );
});

it("phase full turns preserve the exact CPA parameter equivalence", () => {
  expect(calculateCpa({ ...INITIAL, phase: 360 }).result.outgoingPower).toBe(0);
});
