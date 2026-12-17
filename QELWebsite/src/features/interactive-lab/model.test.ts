import { describe, expect, it } from "vitest";
import {
  advanceBias,
  calculateTrace,
  initialSettings,
  operateSource,
  operatePair,
  magnetCurrent,
  modeFrequency,
  positionCoordinates,
  reflectionAt,
  relativeCoupling,
  snapshot,
  toggleBias,
  validateSweep,
} from "./model";

function prepared() {
  const state = initialSettings();
  state.channels.forEach((source, index) => {
    source.power = true;
    source.output = true;
    source.range = 200;
    source.limit = 30;
    source.level = index < 2 ? 146 : 166.3;
    source.target = source.level;
  });
  return state;
}
describe("two YIG / four DC teaching model", () => {
  it("links each source pair for settings, ramping and REMOTE/ESC while keeping the other magnet separate", () => {
    let state = initialSettings();
    const act = (
      action: Parameters<typeof operatePair>[2],
      software = false,
    ) => {
      state = operatePair(state, 1, action, software);
      expect(state.channels[0]).toEqual(state.channels[1]);
      expect(state.channels[2].power).toBe(false);
      expect(state.channels[3].level).toBe(0);
    };
    act({ type: "key", value: "power" });
    act({ type: "key", value: "mA" });
    act({ type: "range", value: 200 });
    act({ type: "limit", value: 25 });
    act({ type: "ceiling", value: 180 });
    act({ type: "key", value: "output" });
    act({ type: "target", value: 14.33 }, true);
    for (let i = 0; i < 20; i++) state = advanceBias(state);
    expect(state.channels[0].level).toBe(14.33);
    expect(state.channels[1]).toEqual(state.channels[0]);
    act({ type: "remote-demo" });
    act({ type: "key", value: "up-2" });
    expect(state.channels[0].level).toBe(14.33);
    act({ type: "key", value: "esc" });
    expect(state.channels[0].remote).toBe(false);
    expect(state.channels[1].output).toBe(true);
    state = operatePair(state, 3, { type: "key", value: "power" });
    expect(state.channels[2].power).toBe(true);
    expect(state.channels[3].power).toBe(true);
    expect(state.channels[0].level).toBe(14.33);
  });
  it("starts four sources switched off at zero without publishing a solved working point", () => {
    expect(
      initialSettings().channels.every(
        (source) =>
          !source.power &&
          !source.output &&
          source.level === 0 &&
          source.target === 0,
      ),
    ).toBe(true);
  });
  it("maps the user’s X/Y/Z axes and mirror-side source numbering to Three world coordinates", () => {
    const original = positionCoordinates(0, { x: 0, y: 0, z: 0 });
    const forward = positionCoordinates(0, { x: 0, y: 100, z: 0 });
    const upward = positionCoordinates(0, { x: 0, y: 0, z: 100 });
    expect(original.x).toBe(3.35);
    expect(positionCoordinates(1, { x: 0, y: 0, z: 0 }).x).toBe(-3.35);
    expect(forward.y).toBe(original.y);
    expect(forward.z).toBeGreaterThan(original.z);
    expect(upward.z).toBe(original.z);
    expect(upward.y).toBeGreaterThan(original.y);
  });
  it("lets software set a target in REMOTE, blocks manual adjustments and returns with ESC without killing output", () => {
    const original = prepared().channels[0];
    let source = operateSource(original, { type: "remote-demo" });
    expect(source.remote).toBe(true);
    const manual = operateSource(source, { type: "key", value: "up-2" });
    expect(manual.level).toBe(original.level);
    expect(manual.note).toBe("remoteLocked");
    source = operateSource(
      source,
      { type: "target", value: original.level + 10 },
      true,
    );
    expect(source.target).toBe(original.level + 10);
    source = operateSource(source, { type: "key", value: "esc" });
    expect(source).toMatchObject({
      remote: false,
      output: true,
      level: original.level,
      target: original.level,
    });
  });
  it("supports voltage/current compliance and an independent current ceiling without inferring voltage-source current", () => {
    let source = {
      ...prepared().channels[0],
      level: 0,
      target: 0,
      output: false,
    };
    source = operateSource(source, { type: "ceiling", value: 80 });
    expect(operateSource(source, { type: "target", value: 81 }).note).toBe(
      "dcCap",
    );
    source = operateSource(source, { type: "limit", value: 25 });
    expect(source.limit).toBe(25);
    source = operateSource(source, { type: "key", value: "V" });
    expect(source.mode).toBe("voltage");
    source = operateSource(source, { type: "limit", value: 60 });
    expect(source.limit).toBe(60);
    source = operateSource(source, { type: "range", value: 30 });
    expect(operateSource(source, { type: "target", value: 31 }).note).toBe(
      "dcCap",
    );
    source = operateSource(source, { type: "key", value: "output" });
    const state = prepared();
    state.channels[0] = source;
    expect(magnetCurrent(state, 0)).toBeNull();
  });
  it("assigns two independent DC sources to each magnet and does not mix their bias", () => {
    const state = prepared();
    expect(state.channels).toHaveLength(4);
    expect(state.positions).toHaveLength(2);
    const untouched = modeFrequency(state, 1);
    const before = magnetCurrent(state, 0);
    state.channels[0].level += 0.02;
    expect(magnetCurrent(state, 0)).toBeCloseTo((before ?? 0) + 0.01);
    expect(modeFrequency(state, 1)).toBeLessThan(untouched);
    state.channels[0].output = false;
    expect(magnetCurrent(state, 0)).toBe(state.channels[1].level / 2);
  });
  it("ramps large targets by at most 1 mA per tick and enforces 200 mA independently", () => {
    let state = prepared();
    state.channels.forEach((channel) => {
      channel.level = 0;
      channel.target = 400;
    });
    state = advanceBias(state);
    expect(state.channels.map((channel) => channel.level)).toEqual([
      1, 1, 1, 1,
    ]);
    for (let i = 0; i < 220; i++) state = advanceBias(state);
    expect(state.channels.map((channel) => channel.level)).toEqual([
      200, 200, 200, 200,
    ]);
    state.channels[0].target = 140.33;
    for (let i = 0; i < 70; i++) state = advanceBias(state);
    expect(state.channels[0].level).toBe(140.33);
  });
  it("requires zero before disabling either power or output, and power before output", () => {
    const channel = prepared().channels[0];
    expect(toggleBias(channel, "power").blocked).toBe("zeroFirst");
    expect(toggleBias(channel, "output").blocked).toBe("zeroFirst");
    const zero = { ...channel, level: 0, target: 0 };
    const off = toggleBias(zero, "power").channel;
    expect(off).toMatchObject({ power: false, output: false });
    expect(toggleBias(off, "output").blocked).toBe("powerFirst");
    const powered = toggleBias(off, "power").channel;
    expect(toggleBias(powered, "output").channel.output).toBe(true);
  });
  it("keeps the sample above the conductor, moves it independently and reduces overlap with height", () => {
    const state = prepared();
    const original = relativeCoupling(state.positions[0]);
    state.positions[0].z = 100;
    expect(relativeCoupling(state.positions[0])).toBeLessThan(original);
    expect(positionCoordinates(0, state.positions[0]).y).toBe(0.18);
    state.positions[0].y = 100;
    expect(relativeCoupling(state.positions[0])).toBeLessThan(0.05);
    expect(positionCoordinates(1, state.positions[1]).x).toBe(-3.35);
  });
  it("produces finite passive reflection and responds to current and spatial phase", () => {
    const state = prepared();
    const trace = calculateTrace(state);
    expect(trace).toHaveLength(1001);
    expect(
      trace.every(
        (point) =>
          Number.isFinite(point.db) &&
          Number.isFinite(point.phase) &&
          point.db <= 0,
      ),
    ).toBe(true);
    const value = reflectionAt(state, 5.0125);
    state.channels[0].level += 0.1;
    const changed = reflectionAt(state, 5.0125);
    expect(changed.re).not.toBeCloseTo(value.re, 4);
    state.positions[1].x = 100;
    const moved = reflectionAt(state, 5.0125);
    expect(moved.im).not.toBeCloseTo(changed.im, 4);
  });
  it("retains an independent snapshot and validates narrow but nonzero sweep windows", () => {
    const state = prepared(),
      saved = snapshot(state);
    state.positions[0].y = 100;
    state.channels[0].level = 0;
    expect(saved.positions[0].y).toBe(0);
    expect(saved.channels[0].level).toBe(146);
    expect(validateSweep(5, 5.000001)).toBe(true);
    expect(validateSweep(5, 5)).toBe(false);
    expect(validateSweep(6, 5)).toBe(false);
    expect(validateSweep(NaN, 5)).toBe(false);
    expect(validateSweep(0, 31)).toBe(false);
  });
});
