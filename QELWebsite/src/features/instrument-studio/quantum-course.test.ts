import { describe, it, expect } from "vitest";
import { initialQuantum, quantumReducer, type QuantumAction } from "./state";
import {
  quantumLessons,
  quantumTaskPassed,
  simulateQuantumLesson,
} from "./quantumCourse";
import { parseProgress, prerequisitesReady, requiredLessons } from "./progress";

describe("SHFQC Time Domain hands-on course", () => {
  it.each(quantumLessons.map((lesson, index) => ({ lesson, index })))(
    "completes lesson $index using actual accepted reducer actions",
    ({ lesson, index }) => {
      let state = simulateQuantumLesson(index, initialQuantum);
      for (const task of lesson.tasks) {
        const event: QuantumAction =
          task.event === "setting"
            ? {
                type: "setting",
                key: task.key!,
                value: task.value as number | string,
              }
            : ({ type: task.event } as QuantumAction);
        const after = quantumReducer(state, event);
        expect(
          quantumTaskPassed(task, state, event, after),
          `${lesson.title[1]}: ${task.label[1]}`,
        ).toBe(true);
        state = after;
      }
      expect(new URL(lesson.source).hostname).toBe("docs.zhinst.com");
      expect(lesson.text.every(Boolean)).toBe(true);
    },
  );
  it("does not count incorrect values, blocked actions or unrelated keys", () => {
    const state = simulateQuantumLesson(1, initialQuantum);
    const task = quantumLessons[1]!.tasks[0]!;
    for (const event of [
      { type: "setting", key: "center", value: 6.1 },
      { type: "setting", key: "offset", value: 0 },
      { type: "setting", key: "center", value: NaN },
      { type: "upload" },
    ] as QuantumAction[]) {
      expect(
        quantumTaskPassed(task, state, event, quantumReducer(state, event)),
      ).toBe(false);
    }
    const locked = { ...state, running: true };
    const event = { type: "setting", key: "center", value: 6 } as const;
    expect(
      quantumTaskPassed(task, locked, event, quantumReducer(locked, event)),
    ).toBe(false);
  });
  it("accepts Enter confirmation of a valid unchanged numeric value", () => {
    const state = simulateQuantumLesson(1, initialQuantum);
    const event = { type: "setting", key: "center", value: 6 } as const;
    expect(
      quantumTaskPassed(
        quantumLessons[1]!.tasks[0]!,
        state,
        event,
        quantumReducer(state, event),
      ),
    ).toBe(true);
  });
  it("does not mistake rejected Run or Acquire for successful operation", () => {
    const state = simulateQuantumLesson(3, initialQuantum);
    const event = { type: "run" } as const;
    expect(
      quantumTaskPassed(
        quantumLessons[3]!.tasks[2]!,
        state,
        event,
        quantumReducer(state, event),
      ),
    ).toBe(false);
    const qa = simulateQuantumLesson(6, initialQuantum);
    const acquire = { type: "acquire" } as const;
    expect(
      quantumTaskPassed(
        quantumLessons[6]!.tasks[3]!,
        qa,
        acquire,
        quantumReducer(qa, acquire),
      ),
    ).toBe(false);
  });
  it("keeps new course progress separate and does not add laboratory prerequisites", () => {
    expect(
      parseProgress(
        '["quantum-0","quantum-time-v1-0","quantum-time-v1-8","quantum-time-v1-9"]',
      ),
    ).toEqual(["quantum-0", "quantum-time-v1-0", "quantum-time-v1-8"]);
    expect(prerequisitesReady(["quantum-time-v1-8"])).toBe(false);
    expect(prerequisitesReady(Object.values(requiredLessons).flat())).toBe(
      true,
    );
  });
});
