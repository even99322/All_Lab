import { describe, it, expect } from "vitest";
import { initialVna, vnaReducer, vnaResponse } from "./state";
import { initialZnaUi, operateZna } from "./znaControls";
import type { ZnaUi } from "./znaControls";
import type { VnaState } from "./state";
import { vnaLessons, acceptsCourseTask, courseCue } from "./vnaCourse";
import { znaSofttool, softtoolKeys } from "./znaSofttools";
import { traceData, traceValue, createTrace } from "./vnaTraceData";
import {
  encodeRecall,
  decodeRecall,
  applyRecall,
  recallMaxBytes,
} from "./znaRecall";
const ready = (): ZnaUi => ({ ...initialZnaUi, power: true });
function action(ui: ZnaUi, state: VnaState, id: string) {
  const result = operateZna(ui, state, id);
  return {
    id,
    beforeUi: ui,
    ui: result.ui,
    state: result.actions.reduce(vnaReducer, state),
  };
}
describe("ZNA hands-on course", () => {
  it("requires all 11 user-requested lessons and only accepted operations", () => {
    expect(vnaLessons).toHaveLength(11);
    const task = vnaLessons[0]!.tasks[0]!;
    const ui = { ...ready(), field: "start" as const, entry: "9" };
    expect(acceptsCourseTask(task, action(ui, initialVna, "↵"))).toBe(false);
    expect(
      acceptsCourseTask(task, action({ ...ui, entry: null }, initialVna, "↵")),
    ).toBe(true);
    expect(
      acceptsCourseTask(task, action({ ...ui, entry: "5.2" }, initialVna, "↵")),
    ).toBe(true);
    expect(
      acceptsCourseTask(
        task,
        action({ ...ui, entry: "5.2", remote: true }, initialVna, "↵"),
      ),
    ).toBe(false);
  });
  it("routes the pulse through menu, tab, field and ENTER", () => {
    const task = vnaLessons[6]!.tasks[1]!;
    expect(courseCue(task, ready())).toBe("Pwr Bw Avg");
    const ui = { ...ready(), menu: "Pwr Bw Avg" };
    expect(courseCue(task, ui)).toBe("tab:Pwr Bw Avg:Average");
    const tab = { ...ui, softTabs: { "Pwr Bw Avg": "Average" } };
    expect(courseCue(task, tab)).toBe("Averages");
    expect(courseCue(task, { ...tab, field: "averages" })).toBe("↵");
  });
  it("does not award RF/Hold/Add Trace tasks for blocked actions", () => {
    expect(
      acceptsCourseTask(
        vnaLessons[9]!.tasks[1]!,
        action(ready(), initialVna, "Continuous"),
      ),
    ).toBe(false);
    const on = { ...initialVna, rf: true, continuous: true };
    expect(
      acceptsCourseTask(vnaLessons[9]!.tasks[2]!, action(ready(), on, "Hold")),
    ).toBe(true);
    const cap = {
      ...ready(),
      traces: Array.from({ length: 8 }, (_, i) => createTrace(i + 1)),
    };
    expect(
      acceptsCourseTask(
        vnaLessons[10]!.tasks[0]!,
        action(cap, initialVna, "Add Trace"),
      ),
    ).toBe(false);
  });
  it("keeps averaging factor when disabled and restores its noise effect when enabled", () => {
    const configured = { ...initialVna, averages: 4 };
    const off = action(ready(), configured, "Average Toggle").state;
    expect(off).toMatchObject({ averageEnabled: false, averages: 4 });
    const on = action(ready(), off, "Average Toggle").state;
    expect(on).toMatchObject({ averageEnabled: true, averages: 4 });
    const baseline = vnaResponse(5.4, { ...configured, averages: 1 }).db;
    expect(vnaResponse(5.4, off).db).toBe(baseline);
    expect(vnaResponse(5.4, on).db).not.toBe(baseline);
  });
  it("uses actual real and imaginary components without changing complex magnitude", () => {
    for (const format of ["real", "imag"] as const) {
      const e = action(
        ready(),
        initialVna,
        format === "real" ? "Real" : "Imag",
      );
      expect(e.state.format).toBe(format);
      const data = traceData(e.ui.traces[0]!, e.state, e.ui.portDelays, true);
      for (const p of data) {
        expect(traceValue(p, format)).toBe(format === "real" ? p.re : p.im);
        expect(Math.hypot(p.re, p.im)).toBeCloseTo(10 ** (p.db / 20), 10);
      }
    }
  });
  it("reaches each manual softtool with unique hit regions and disabled unsupported tabs", () => {
    for (const menu of [
      "Stimulus",
      "Scale",
      "Format",
      "Meas",
      "Cal",
      "Sweep",
      "Pwr Bw Avg",
      "Offset Embed",
      "File Print",
    ]) {
      const opened = action(ready(), initialVna, menu);
      expect(opened.ui.menu).toBe(menu);
      const layout = znaSofttool(opened.ui, initialVna)!;
      expect(layout).not.toBeNull();
      const keys = softtoolKeys(layout);
      expect(new Set(keys.map((k) => `${k.id}:${k.slot}`)).size).toBe(
        keys.length,
      );
      expect(keys.every((k) => k.x >= 649 && k.x <= 809 && k.y < 558)).toBe(
        true,
      );
    }
    const e = action(ready(), initialVna, "tab:Meas:Noise Figure");
    expect(e.ui.softTabs.Meas).toBeUndefined();
  });
});
describe("ZNA local settings recall", () => {
  it("round trips formats, averaging, independent traces and port delays, with safe acquisition state", () => {
    const ui = {
      ...ready(),
      traces: [createTrace(1, "S21", "imag"), createTrace(2, "S11", "smith")],
      portDelays: { 1: 0.65, 2: 0.45, 3: 0, 4: 0 },
      delayPort: 2,
    };
    const state = {
      ...initialVna,
      averageEnabled: false,
      averages: 8,
      rf: true,
      continuous: true,
      count: 9,
    };
    const parsed = decodeRecall(encodeRecall(ui, state));
    const result = applyRecall(parsed, ui);
    expect(result.state).toMatchObject({
      rf: false,
      continuous: false,
      capture: null,
      count: 0,
      averageEnabled: false,
      averages: 8,
      format: "imag",
    });
    expect(result.ui.traces.map((t) => t.format)).toEqual(["imag", "smith"]);
    expect(result.ui.portDelays).toEqual(ui.portDelays);
    expect(result.ui.traces.every((t) => t.memory === null)).toBe(true);
    expect(encodeRecall(ui, state)).not.toMatch(
      /completed|qel-instrument|standards|calibrated|password|token/,
    );
  });
  it("rejects malformed/foreign/oversized files and invalid values without mutation", () => {
    const ui = ready(),
      state = { ...initialVna };
    const serialized = encodeRecall(ui, state);
    for (const text of [
      "broken",
      "{}",
      "x".repeat(recallMaxBytes + 1),
      serialized.replace('"version": 1', '"version": 9'),
      serialized.replace('"stop": 7', '"stop": 3'),
      serialized.replace('"power": -20', '"power": 100'),
      serialized.replace('"division": 10', '"division": 0'),
      serialized.replace('"format": "log"', '"format": "unknown"'),
      serialized.replace('"id": 2', '"id": 1'),
      serialized.replace('"averageEnabled": true', '"averageEnabled": "true"'),
    ])
      expect(() => decodeRecall(text)).toThrow();
    expect(ui).toEqual(ready());
    expect(state).toEqual(initialVna);
  });
});

it("confirms existing valid numeric settings with ENTER without requiring a changed draft", () => {
  const cases = [
    { task: vnaLessons[0]!.tasks[0]!, field: "start", state: initialVna },
    { task: vnaLessons[0]!.tasks[1]!, field: "stop", state: initialVna },
    { task: vnaLessons[0]!.tasks[2]!, field: "center", state: initialVna },
    { task: vnaLessons[0]!.tasks[3]!, field: "span", state: initialVna },
    {
      task: vnaLessons[5]!.tasks[0]!,
      field: "points",
      state: { ...initialVna, points: 401 },
    },
    {
      task: vnaLessons[6]!.tasks[0]!,
      field: "power",
      state: { ...initialVna, power: -10 },
    },
    {
      task: vnaLessons[6]!.tasks[1]!,
      field: "averages",
      state: { ...initialVna, averages: 4 },
    },
    { task: vnaLessons[7]!.tasks[2]!, field: "delay", state: initialVna },
  ];
  for (const item of cases) {
    const ui = {
      ...ready(),
      field: item.field as ZnaUi["field"],
      entry: null,
      portDelays: { 1: 0.65, 2: 0, 3: 0, 4: 0 },
    };
    expect(acceptsCourseTask(item.task, action(ui, item.state, "↵"))).toBe(
      true,
    );
  }
});

it("accepts Unicode minus/full-width numerals and preserves invalid draft rejection", () => {
  const ui = { ...ready(), field: "power" as const, entry: " −１０ " };
  for (const key of ["↵", "Enter", "ENTER", "NumpadEnter"])
    expect(action(ui, initialVna, key).state.power).toBe(-10);
  for (const entry of ["", "-", "−", "9GHz", "Infinity", "NaN"]) {
    const result = action(
      { ...ready(), field: "start", entry },
      initialVna,
      "↵",
    );
    expect(result.state.start).toBe(initialVna.start);
    expect(result.ui.info).toBe("invalid");
  }
});

it("makes File an explanatory lesson with no saved/recalled-file requirement", () => {
  const lesson = vnaLessons[8]!;
  expect(lesson.tasks.map((t) => t.event)).toEqual([
    "press:File Print",
    "file-read",
  ]);
  expect(
    acceptsCourseTask(lesson.tasks[1]!, {
      id: "file-read",
      beforeUi: ready(),
      ui: { ...ready(), menu: "File Print" },
      state: initialVna,
    }),
  ).toBe(true);
  expect(
    acceptsCourseTask(lesson.tasks[1]!, {
      id: "file-read",
      beforeUi: ready(),
      ui: ready(),
      state: initialVna,
    }),
  ).toBe(false);
});
