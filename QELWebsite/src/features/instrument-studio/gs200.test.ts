import { describe, it, expect } from "vitest";
import { dcReducer, initialDc as bootDc, dcReadout, dcDigits } from "./state";
import { panelKeys } from "./gs200Panel";
const initialDc = { ...bootDc, power: true, range: 200, limit: 30 };
const press = (s: typeof initialDc, ...keys: string[]) =>
  keys.reduce((state, value) => dcReducer(state, { type: "key", value }), s);
describe("GS200 physical keys", () => {
  it("assigns each of the twelve arrow keys to its own numeral or editing key", () => {
    let s = press(initialDc, "numlock");
    s = press(
      s,
      "up-0",
      "up-1",
      "up-2",
      "up-3",
      "up-4",
      "down-0",
      "down-1",
      "down-2",
      "down-3",
      "down-4",
    );
    expect(s.entry).toBe("1234567890");
    s = press(s, "up-5", "esc", "down-4", "down-5", "up-3", "up-4");
    expect(s.entry).toBe("0.45");
    expect(press(s, "up-5").entry).toBe("0.4");
  });
  it("ENTER records a target without jumping current; ESC cancels drafts", () => {
    const on = press(initialDc, "output", "up-2");
    const typed = press(on, "numlock", "up-0", "down-4");
    expect(typed.entry).toBe("10");
    expect(press(typed, "enter")).toMatchObject({
      level: 1,
      target: 10,
      entry: null,
      output: true,
    });
    expect(press(typed, "esc")).toMatchObject({
      level: 1,
      target: 0,
      entry: null,
      screen: "source",
    });
  });
  it("each pair adjusts a different displayed digit with NUM LOCK off", () => {
    const on = press(initialDc, "output");
    const increments = [100, 10, 1, 0.1, 0.01, 0.001];
    increments.forEach((value, i) => {
      expect(press(on, `up-${i}`).level).toBe(value > 1 ? 0 : value);
      if (value > 1) expect(press(on, `up-${i}`).note).toBe("dcJumpBlocked");
      expect(press(press(on, `up-${i}`), `down-${i}`).level).toBe(0);
    });
    expect(dcReadout(press(on, "up-2")).value).toBe("001.000");
    expect(dcDigits({ ...initialDc, range: 1 })).toEqual([
      1, 0.1, 0.01, 0.001, 0.0001, 0.00001,
    ]);
  });
  it("POWER and Range cannot abruptly remove nonzero current", () => {
    const running = press(initialDc, "output", "up-2");
    expect(press(running, "power")).toMatchObject({
      power: true,
      output: true,
      level: 1,
      note: "rampDown",
    });
    expect(press(running, "range-down")).toMatchObject({
      range: 200,
      output: true,
      level: 1,
      note: "rangeLocked",
    });
    const off = press(running, "down-2", "output", "power");
    expect(off).toMatchObject({ power: false, output: false, level: 0 });
    expect(press(off, "output").output).toBe(false);
    expect(press(off, "power").output).toBe(false);
  });
  it("LIMIT edits independently, and invalid drafts preserve the previous limit", () => {
    const edit = press(
      initialDc,
      "limit",
      "numlock",
      "up-1",
      "down-4",
      "enter",
    );
    expect(edit).toMatchObject({ limit: 20, screen: "source", level: 0 });
    const invalid = press(
      initialDc,
      "limit",
      "numlock",
      "up-3",
      "down-4",
      "enter",
    );
    expect(invalid).toMatchObject({
      limit: 30,
      screen: "limit",
      note: "dcCap",
    });
  });
  it("rejects 201 mA and keeps all reference controls represented", () => {
    expect(
      press(initialDc, "numlock", "up-1", "down-4", "up-0", "enter"),
    ).toMatchObject({ target: 0, note: "dcCap" });
    expect(new Set(panelKeys.map((k) => k.id)).size).toBe(panelKeys.length);
    for (const id of [
      "power",
      "esc",
      "numlock",
      "sign",
      "output",
      "V",
      "mV",
      "mA",
      "enter",
      "range-up",
      "range-down",
      "utility",
      "setup",
      "limit",
      "measure",
      "program",
      "hold",
      "step",
      "run",
    ])
      expect(panelKeys.some((k) => k.id === id)).toBe(true);
  });
  it("keeps increments and source levels at the visible instrument resolution", () => {
    expect(
      dcReducer(initialDc, { type: "step", value: 0.000001 }),
    ).toMatchObject({ step: 1, note: "invalidNumber" });
    expect(
      dcReducer(
        { ...initialDc, output: true },
        { type: "level", value: 0.000001 },
      ).level,
    ).toBe(0);
    const small = {
      ...initialDc,
      mode: "voltage" as const,
      range: 0.01,
      output: true,
    };
    expect(press(small, "up-5").level).toBe(0.0000001);
    expect(dcReadout(press(small, "up-5"))).toEqual({
      unit: "mV",
      value: "00.0001",
    });
  });
  it("runs the requested powered-off → 30 V → 200 mA → 140.330 mA accident exercise", () => {
    expect(bootDc).toMatchObject({ power: false, output: false, level: 0 });
    let s = press(
      bootDc,
      "power",
      "limit",
      "numlock",
      "up-2",
      "down-4",
      "enter",
      "range-up",
      "range-up",
      "range-up",
      "numlock",
      "output",
    );
    expect(s).toMatchObject({
      power: true,
      limit: 30,
      range: 200,
      output: true,
      level: 0,
      numLock: false,
    });
    for (let i = 0; i < 145; i++)
      s = dcReducer(s, { type: "repeat-key", value: "up-2", ceiling: 140 });
    expect(s.level).toBe(140);
    s = press(s, "up-3", "up-3", "up-3", "up-4", "up-4", "up-4");
    expect(s.level).toBe(140.33);
    expect(dcReadout(s).value).toBe("140.330");
    expect(press(s, "range-down")).toMatchObject({
      level: 140.33,
      range: 200,
      output: true,
      note: "rangeLocked",
    });
    const accident = dcReducer(s, { type: "range-accident" });
    expect(accident).toMatchObject({
      range: 100,
      level: 0,
      rangeAccident: true,
      note: "rangeAccident",
      output: true,
    });
    expect(accident.history.at(-1)).toBe(0);
    expect(press(accident, "output").output).toBe(false);
  });
  it("requires the full accident prerequisite and never exposes the transition in ordinary practice", () => {
    for (const s of [
      bootDc,
      initialDc,
      { ...initialDc, level: 140.33, output: false },
      { ...initialDc, level: 140, output: true },
    ]) {
      expect(dcReducer(s, { type: "range-accident" })).toMatchObject({
        level: s.level,
        range: s.range,
        note: "accidentPrerequisite",
        rangeAccident: false,
      });
    }
  });
  it("ESC exits software REMOTE while preserving current, range, compliance and output", () => {
    const running = { ...initialDc, output: true, level: 140.33 };
    const remote = dcReducer(running, { type: "remote-demo" });
    expect(remote).toMatchObject({
      remote: true,
      level: 140.33,
      range: 200,
      limit: 30,
      output: true,
    });
    expect(press(remote, "up-2")).toMatchObject({
      level: 140.33,
      note: "remoteLocked",
    });
    expect(dcReducer(remote, { type: "level", value: 0 })).toMatchObject({
      level: 140.33,
      note: "remoteLocked",
    });
    expect(press(remote, "esc")).toMatchObject({
      remote: false,
      level: 140.33,
      range: 200,
      limit: 30,
      output: true,
      note: "returnedLocal",
    });
  });
  it("never performs the controlled Range accident while software holds REMOTE", () => {
    const remote = { ...initialDc, output: true, level: 140.33, remote: true };
    expect(dcReducer(remote, { type: "range-accident" })).toMatchObject({
      level: 140.33,
      range: 200,
      rangeAccident: false,
      note: "remoteLocked",
    });
  });
  it("blocks large current changes in both directions through every ordinary entry point", () => {
    const on = { ...initialDc, output: true };
    for (const value of [10, 100, 200])
      expect(dcReducer(on, { type: "level", value })).toMatchObject({
        level: 0,
        note: "dcJumpBlocked",
      });
    expect(press(on, "up-0")).toMatchObject({
      level: 0,
      note: "dcJumpBlocked",
    });
    expect(dcReducer(on, { type: "repeat-key", value: "up-0" })).toMatchObject({
      level: 0,
      note: "dcJumpBlocked",
    });
    const running = { ...on, level: 140.33 };
    expect(press(running, "down-0")).toMatchObject({
      level: 140.33,
      note: "dcJumpBlocked",
    });
    expect(dcReducer(running, { type: "level", value: 0 })).toMatchObject({
      level: 140.33,
      note: "dcJumpBlocked",
    });
    expect(dcReducer(running, { type: "step", value: 100 })).toMatchObject({
      step: 1,
      note: "dcJumpBlocked",
    });
    expect(
      press(press(on, "numlock", "up-0", "down-4", "down-4"), "enter"),
    ).toMatchObject({ target: 100, level: 0 });
  });
});
