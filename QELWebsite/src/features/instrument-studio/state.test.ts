import { describe, it, expect } from "vitest";
import {
  dcReducer,
  initialDc as bootDc,
  dcMaximum,
  currentRanges,
  voltageRanges,
  vnaReducer,
  initialVna,
  standards,
  quantumReducer,
  initialQuantum,
} from "./state";
import { lessons } from "./content";
const initialDc = { ...bootDc, power: true, range: 200, limit: 30 };
describe("DC lab operating interlocks", () => {
  it("requires OUTPUT at zero before increasing current", () => {
    expect(dcReducer(initialDc, { type: "level", value: 20 })).toMatchObject({
      output: false,
      level: 0,
      note: "zeroOnFirst",
    });
    const on = dcReducer(initialDc, { type: "output" });
    expect(on).toMatchObject({ output: true, level: 0 });
    expect(dcReducer(on, { type: "level", value: 1 })).toMatchObject({
      output: true,
      level: 1,
    });
  });
  it("cannot disable OUTPUT, change Range/mode, or reset at nonzero current", () => {
    const s = { ...initialDc, output: true, level: 25 };
    expect(dcReducer(s, { type: "output" })).toMatchObject({
      output: true,
      level: 25,
      note: "rampDown",
    });
    expect(dcReducer(s, { type: "reset" })).toMatchObject({
      output: true,
      level: 25,
    });
    expect(dcReducer(s, { type: "range", value: 1 })).toMatchObject({
      range: 200,
      level: 25,
      output: true,
      note: "rangeLocked",
    });
    expect(dcReducer(s, { type: "mode", value: "V" })).toMatchObject({
      mode: "current",
      level: 25,
      output: true,
    });
    let zero = s;
    for (let i = 24; i >= 0; i--)
      zero = dcReducer(zero, { type: "level", value: i });
    expect(dcReducer(zero, { type: "output" })).toMatchObject({
      output: false,
      level: 0,
    });
  });
  it("locks Range even at zero while OUTPUT is on", () => {
    expect(
      dcReducer({ ...initialDc, output: true }, { type: "range", value: 100 }),
    ).toMatchObject({ range: 200, note: "rangeLocked" });
  });
  it("enforces 200 mA and 30 V regardless of nominal overrange capability", () => {
    const s = { ...initialDc, output: true };
    expect(dcReducer(s, { type: "level", value: 201 }).level).toBe(0);
    expect(
      dcReducer({ ...s, level: 199 }, { type: "level", value: 200 }).level,
    ).toBe(200);
    const v = { ...s, mode: "voltage" as const, range: 30 };
    expect(dcReducer(v, { type: "level", value: 30 }).level).toBe(30);
    expect(dcReducer(v, { type: "level", value: 32 }).level).toBe(0);
  });
  it("uses manual range tables and overrange, not nominal-only clipping", () => {
    expect(currentRanges).toEqual([1, 10, 100, 200]);
    expect(voltageRanges).toEqual([0.01, 0.1, 1, 10, 30]);
    expect(dcMaximum({ mode: "current", range: 100 })).toBe(120);
    expect(dcMaximum({ mode: "voltage", range: 0.1 })).toBe(0.12);
    expect(
      dcReducer(
        { ...initialDc, range: 1, output: true },
        { type: "level", value: 1.3 },
      ).level,
    ).toBe(0);
  });
  it("sets current or voltage compliance correctly and protects fixed low ranges", () => {
    expect(dcReducer(initialDc, { type: "limit", value: 31 }).limit).toBe(30);
    const v = dcReducer(initialDc, { type: "mode", value: "V" });
    expect(dcReducer(v, { type: "limit", value: 200 }).limit).toBe(200);
    expect(dcReducer(v, { type: "limit", value: 201 }).limit).toBe(10);
    expect(
      dcReducer(dcReducer(initialDc, { type: "mode", value: "mV" }), {
        type: "limit",
        value: 20,
      }).note,
    ).toBe("fixedLimit");
  });
  it.each([NaN, Infinity, -1])("rejects invalid source %s", (value) => {
    expect(
      dcReducer({ ...initialDc, output: true }, { type: "level", value }).level,
    ).toBe(0);
  });
});
describe("Numeric target does not jump active current", () => {
  it("records a target while leaving source unchanged, including a zero shutdown target", () => {
    const source = { ...initialDc, output: true, level: 50 };
    const target = dcReducer(source, { type: "target", value: 0 });
    expect(target).toMatchObject({
      level: 50,
      target: 0,
      output: true,
      note: "targetSet",
    });
    expect(dcReducer(target, { type: "output" })).toMatchObject({
      output: true,
      level: 50,
    });
  });
  it("rejects targets over laboratory limits", () => {
    expect(dcReducer(initialDc, { type: "target", value: 201 }).target).toBe(0);
    expect(
      dcReducer(
        { ...initialDc, mode: "voltage", range: 30 },
        { type: "target", value: 32 },
      ).target,
    ).toBe(0);
  });
});

describe("VNA acquisition and calibration demonstration", () => {
  it("separates RF from hold and prevents acquisition with RF off", () => {
    expect(vnaReducer(initialVna, { type: "single" }).capture).toBeNull();
    let s = vnaReducer(initialVna, { type: "rf" });
    s = vnaReducer(s, { type: "continuous" });
    s = vnaReducer(s, { type: "hold" });
    expect(s).toMatchObject({ rf: true, continuous: false, count: 1 });
    expect(vnaReducer(s, { type: "rf" })).toMatchObject({
      rf: false,
      continuous: false,
    });
  });
  it("retains captured settings while the editable configuration changes", () => {
    let s = vnaReducer(vnaReducer(initialVna, { type: "rf" }), {
      type: "single",
    });
    s = vnaReducer(s, { type: "setting", key: "points", value: 801 });
    expect(s.points).toBe(801);
    expect(s.capture?.points).toBe(201);
    expect(vnaReducer(s, { type: "single" }).capture?.points).toBe(801);
  });
  it("rejects invalid sweep windows and powers", () => {
    expect(
      vnaReducer(initialVna, { type: "setting", key: "start", value: 7 }).start,
    ).toBe(5);
    expect(
      vnaReducer(initialVna, { type: "setting", key: "power", value: 10 })
        .power,
    ).toBe(-20);
    expect(vnaReducer(initialVna, { type: "marker", value: NaN }).marker).toBe(
      6,
    );
  });
  it("requires exactly seven unique standards, then labels a demo calibration", () => {
    let s = vnaReducer(initialVna, { type: "rf" });
    expect(vnaReducer(s, { type: "applyCal" }).calibrated).toBe(false);
    for (const value of standards) s = vnaReducer(s, { type: "cal", value });
    s = vnaReducer(s, { type: "cal", value: "P1 Open" });
    expect(s.standards).toHaveLength(7);
    s = vnaReducer(s, { type: "applyCal" });
    expect(s).toMatchObject({ calibrated: true, note: "calDemo" });
    expect(
      vnaReducer(s, { type: "setting", key: "start", value: 4 }),
    ).toMatchObject({ calibrated: false, standards: [] });
  });
});
describe("SHFQC local LabOne workflow", () => {
  it("needs a session, output and prepared waveform before playback", () => {
    expect(quantumReducer(initialQuantum, { type: "run" }).note).toBe(
      "sessionFirst",
    );
    let s = quantumReducer(initialQuantum, { type: "session" });
    expect(quantumReducer(s, { type: "run" }).running).toBe(false);
    s = quantumReducer(s, { type: "output" });
    s = quantumReducer(s, { type: "upload" });
    expect(quantumReducer(s, { type: "run" }).running).toBe(true);
  });
  it("waits for an external demo trigger and keeps output separate from Stop", () => {
    let s = quantumReducer(initialQuantum, { type: "session" });
    s = quantumReducer(s, {
      type: "setting",
      key: "trigger",
      value: "external",
    });
    s = quantumReducer(quantumReducer(s, { type: "output" }), {
      type: "upload",
    });
    s = quantumReducer(s, { type: "run" });
    expect(s).toMatchObject({ waiting: true, running: false });
    s = quantumReducer(s, { type: "trigger" });
    expect(s).toMatchObject({ waiting: false, running: true });
    expect(quantumReducer(s, { type: "stop" })).toMatchObject({
      running: false,
      output: true,
    });
  });
  it("respects RF center steps, waveform granularity, amplitude and input ranges", () => {
    const s = quantumReducer(initialQuantum, { type: "session" });
    expect(
      quantumReducer(s, { type: "setting", key: "center", value: 6.1 }).center,
    ).toBe(6);
    expect(
      quantumReducer(s, { type: "setting", key: "samples", value: 33 }).samples,
    ).toBe(256);
    expect(
      quantumReducer(s, { type: "setting", key: "amplitude", value: 1.1 })
        .amplitude,
    ).toBe(0.5);
    expect(
      quantumReducer(s, { type: "setting", key: "inputRange", value: -55 })
        .inputRange,
    ).toBe(-20);
  });
  it("locks configuration during QA acquisition and cancels on output off", () => {
    let s = quantumReducer(initialQuantum, { type: "session" });
    s = quantumReducer(s, { type: "setting", key: "channel", value: "qa" });
    s = quantumReducer(quantumReducer(s, { type: "output" }), {
      type: "input",
    });
    s = quantumReducer(s, { type: "acquire" });
    expect(s.acquiring).toBe(true);
    expect(
      quantumReducer(s, { type: "setting", key: "center", value: 7 }).center,
    ).toBe(6);
    const finished = quantumReducer(s, { type: "finish" });
    expect(finished).toMatchObject({
      acquiring: false,
      results: 1,
      note: "resultsDemo",
    });
    expect(
      quantumReducer(quantumReducer(s, { type: "output" }), { type: "finish" })
        .results,
    ).toBe(0);
  });
  it("requires preparing a readout pulse in Readout mode", () => {
    let s = quantumReducer(initialQuantum, { type: "session" });
    s = quantumReducer(s, { type: "setting", key: "channel", value: "qa" });
    s = quantumReducer(s, { type: "setting", key: "mode", value: "readout" });
    s = quantumReducer(quantumReducer(s, { type: "output" }), {
      type: "input",
    });
    expect(quantumReducer(s, { type: "acquire" }).acquiring).toBe(false);
    expect(
      quantumReducer(quantumReducer(s, { type: "upload" }), { type: "acquire" })
        .acquiring,
    ).toBe(true);
  });
});
describe("source-backed procedures", () => {
  it("has seven DC/SHFQC and eleven VNA steps with bilingual original summaries and official links", () => {
    expect(lessons.dc).toHaveLength(7);
    expect(lessons.vna).toHaveLength(11);
    expect(lessons.quantum).toHaveLength(7);
    for (const lesson of Object.values(lessons).flat()) {
      expect(lesson.text["zh-TW"]).toBeTruthy();
      expect(lesson.text.en).toBeTruthy();
      expect(new URL(lesson.source).hostname).toMatch(
        /yokogawa|rohde-schwarz|zhinst/,
      );
    }
  });
});
