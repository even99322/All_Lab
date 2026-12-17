import { useState } from "react";
import { useLessonProgress } from "./progress";
import { quantumReducer, type QuantumAction, type QuantumState } from "./state";
import {
  quantumLessons,
  quantumLessonStart,
  quantumProgressPrefix,
  quantumTaskPassed,
} from "./quantumCourse";

export function useQuantumCourse(
  state: QuantumState,
  dispatch: (action: QuantumAction) => void,
  tab: string,
  setTab: (tab: string) => void,
) {
  const [cursor, setCursor] = useState({ lesson: 0, task: 0 });
  const [completed, save] = useLessonProgress();
  const item = quantumLessons[cursor.lesson]!;
  const task = item.tasks[cursor.task];
  const requiredChannel = cursor.lesson >= 5 ? "qa" : "sg";
  const wrongChannel = cursor.lesson > 0 && state.channel !== requiredChannel;
  const select = (lesson: number) => {
    if (!quantumLessons[lesson]) return;
    for (const action of quantumLessonStart(lesson)) dispatch(action);
    setTab("In/Out");
    setCursor({ lesson, task: 0 });
  };
  const perform = (event: QuantumAction) => {
    const next = quantumReducer(state, event);
    dispatch(event);
    if (!task || wrongChannel || !quantumTaskPassed(task, state, event, next))
      return;
    if (cursor.task + 1 === item.tasks.length) {
      const key = `${quantumProgressPrefix}-${cursor.lesson}`;
      save((before) => (before.includes(key) ? before : [...before, key]));
    }
    setCursor({ lesson: cursor.lesson, task: cursor.task + 1 });
  };
  const target = !task
    ? null
    : !state.session
      ? "session"
      : (state.running || state.waiting || state.acquiring) &&
          (task.event === "setting" ||
            wrongChannel ||
            (task.event === "trigger" && state.running))
        ? "stop"
        : wrongChannel
          ? "channel"
          : (task.event === "run" || task.event === "acquire") && !state.output
            ? "output"
            : task.event === "acquire" && !state.input
              ? "input"
              : (task.event === "run" ||
                    (task.event === "acquire" && state.mode === "readout")) &&
                  !state.uploaded
                ? "upload"
                : task.event === "trigger" && !state.waiting
                  ? "run"
                  : task.tab && task.tab !== tab
                    ? `tab:${task.tab}`
                    : task.target;
  return {
    ...cursor,
    item,
    current: task,
    target,
    channelTarget: task?.key === "channel" ? task.value : requiredChannel,
    completed,
    select,
    perform,
    pulse: (key: string) => target === key,
  };
}
