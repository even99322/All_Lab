import { describe, it, expect } from "vitest";
import { operateZna, initialZnaUi } from "./znaControls";
import { initialVna, vnaReducer } from "./state";
import type { ZnaUi } from "./znaControls";
import type { VnaState } from "./state";
function operate(
  ids: string[],
  ui: ZnaUi = { ...initialZnaUi, power: true },
  s: VnaState = { ...initialVna },
) {
  for (const id of ids) {
    const r = operateZna(ui, s, id);
    ui = r.ui;
    for (const a of r.actions) s = vnaReducer(s, a);
  }
  return { ui, s };
}
describe("ZNA front controls", () => {
  it("edits each numeral independently and applies only on ENTER", () => {
    const r = operate(["Start", "5", ".", "2"]);
    expect(r.ui.entry).toBe("5.2");
    expect(r.s.start).toBe(5);
    const applied = operate(["↵"], r.ui, r.s);
    expect(applied.s.start).toBe(5.2);
    expect(applied.ui.menu).toBe("Stimulus");
  });
  it("ESC cancels draft and retains acquisition/RF settings", () => {
    const r = operate([
      "Pwr Bw Avg",
      "Enable RF (demo)",
      "Single",
      "Start",
      "5",
      ".",
      "4",
      "ESC",
    ]);
    expect(r.ui.entry).toBeNull();
    expect(r.s).toMatchObject({ start: 5, rf: true, count: 1 });
  });
  it("keeps invalid numeric input unapplied, including incomplete negatives", () => {
    const r = operate(["Start", "9", "↵"]);
    expect(r.s.start).toBe(5);
    expect(r.ui.info).toBe("invalid");
    const negative = operate(["Source Power", "−", "↵"]);
    expect(negative.s.power).toBe(-20);
    expect(negative.ui.info).toBe("invalid");
  });
  it("accepts MHz without a frequency-unit error", () => {
    const r = operate(["Start", "5", "1", "0", "0", "MHz"]);
    expect(r.s.start).toBe(5.1);
  });
  it("applies Center/Span atomically and rejects invalid windows", () => {
    const r = operate(["Center", "6", ".", "2", "↵"]);
    expect(r.s.start).toBeCloseTo(5.2);
    expect(r.s.stop).toBeCloseTo(7.2);
    const invalid = operate(["Span", "9", "↵"], r.ui, r.s);
    expect(invalid.s).toEqual(r.s);
    expect(invalid.ui.info).toBe("invalid");
  });
  it("Hold and Off stop acquisition while RF remains on", () => {
    for (const key of ["Hold", "Off"]) {
      const r = operate(["Enable RF (demo)", "Continuous", key]);
      expect(r.s).toMatchObject({ rf: true, continuous: false, count: 1 });
    }
  });
  it("standby stops acquisition and RF, and locks numeric controls", () => {
    const r = operate([
      "Enable RF (demo)",
      "Continuous",
      "power",
      "Start",
      "9",
      "↵",
    ]);
    expect(r.ui.power).toBe(false);
    expect(r.s).toMatchObject({ rf: false, continuous: false, start: 5 });
  });
  it("REMOTE blocks edits; Go to Local retains RF and settings", () => {
    const r = operate([
      "Enable RF (demo)",
      "remote-demo",
      "Start",
      "9",
      "↵",
      "ESC",
    ]);
    expect(r.ui.remote).toBe(true);
    expect(r.s.start).toBe(5);
    const local = operate(["Go to Local"], r.ui, r.s);
    expect(local.ui.remote).toBe(false);
    expect(local.s).toEqual(r.s);
  });
  it("Preset requires confirmation before changing RF or settings", () => {
    const ready = operate(["Enable RF (demo)", "Start", "5", ".", "2", "↵"]);
    const pending = operate(["Preset"], ready.ui, ready.s);
    expect(pending.s).toEqual(ready.s);
    const canceled = operate(["Cancel"], pending.ui, pending.s);
    expect(canceled.s).toEqual(ready.s);
    const confirmed = operate(
      ["Preset", "Confirm Preset"],
      pending.ui,
      pending.s,
    );
    expect(confirmed.s).toEqual(initialVna);
    expect(confirmed.ui.power).toBe(true);
  });
  it("memory retains captured data after further acquisitions", () => {
    const ready = operate(["Enable RF (demo)", "Single", "Data → Memory"]);
    expect(ready.ui.memory?.count).toBe(1);
    const next = operate(["Single"], ready.ui, ready.s);
    expect(next.s.count).toBe(2);
    expect(next.ui.memory?.count).toBe(1);
    expect(operate(["Data → Memory"]).ui.memory).toBeNull();
  });
});
