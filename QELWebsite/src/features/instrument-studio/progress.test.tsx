import { cleanup, screen, act, fireEvent } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { afterEach, describe, it, expect, vi } from "vitest";
import { renderAt } from "../../test/render";
import { LabPrerequisiteGate } from "./LabPrerequisiteGate";
import { LearnedLabAccess } from "./LearnedLabAccess";
import {
  parseProgress,
  progressKey,
  requiredLessons,
  prerequisitesReady,
  prerequisiteCounts,
  saveProgress,
} from "./progress";
afterEach(() => {
  cleanup();
  saveProgress([]);
});
describe("instrument prerequisites", () => {
  it("requires current DC and all 11 new VNA lessons, not duplicates or old course IDs", () => {
    const all = Object.values(requiredLessons).flat();
    expect(prerequisitesReady(all)).toBe(true);
    expect(
      prerequisitesReady([
        ...requiredLessons.dc,
        ...Array.from({ length: 7 }, (_, i) => `vna-${i}`),
      ]),
    ).toBe(false);
    expect(prerequisitesReady(all.slice(1))).toBe(false);
    expect(
      prerequisiteCounts([...requiredLessons.dc, ...requiredLessons.dc]),
    ).toEqual({ dc: 7, vna: 0 });
    expect(parseProgress("bad")).toEqual([]);
    expect(
      parseProgress('["vna-zna-v2-10","vna-zna-v2-10","vna-zna-v2-11",9]'),
    ).toEqual(["vna-zna-v2-10"]);
  });
  it("keeps the lab unmounted until both courses finish, then unlocks immediately", () => {
    saveProgress([]);
    renderAt(
      "/workspace/interactive-lab",
      <LabPrerequisiteGate>
        <div>Live experiment</div>
      </LabPrerequisiteGate>,
    );
    expect(screen.queryByText("Live experiment")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /DC · GS200/ })).toHaveAttribute(
      "href",
      "/workspace/equipment?instrument=dc",
    );
    act(() => saveProgress(requiredLessons.dc));
    expect(screen.queryByText("Live experiment")).not.toBeInTheDocument();
    act(() => saveProgress(Object.values(requiredLessons).flat()));
    expect(screen.getByText("Live experiment")).toBeInTheDocument();
  });
});

it("uses same-session progress when browser persistence is denied", () => {
  const spy = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new DOMException("Denied", "SecurityError");
  });
  saveProgress([]);
  renderAt(
    "/workspace/interactive-lab",
    <LabPrerequisiteGate>
      <div>Session lab</div>
    </LabPrerequisiteGate>,
  );
  fireEvent.click(
    screen.getByRole("button", {
      name: /我已學習 DC 與 VNA，進入互動實驗室/,
    }),
  );
  expect(screen.getByText("Session lab")).toBeInTheDocument();
  spy.mockRestore();
});

it("reacts to another tab completing or clearing the prerequisites", () => {
  saveProgress([]);
  renderAt(
    "/workspace/interactive-lab",
    <LabPrerequisiteGate>
      <div>Shared lab</div>
    </LabPrerequisiteGate>,
  );
  act(() => {
    localStorage.setItem(
      "qel-instrument-lessons-v1",
      JSON.stringify(Object.values(requiredLessons).flat()),
    );
    window.dispatchEvent(
      new StorageEvent("storage", { key: "qel-instrument-lessons-v1" }),
    );
  });
  expect(screen.getByText("Shared lab")).toBeInTheDocument();
  act(() => {
    localStorage.removeItem("qel-instrument-lessons-v1");
    window.dispatchEvent(
      new StorageEvent("storage", { key: "qel-instrument-lessons-v1" }),
    );
  });
  expect(screen.queryByText("Shared lab")).not.toBeInTheDocument();
});

it("manually unlocks both courses, preserves other progress and remains unlocked after remount", () => {
  saveProgress(["quantum-2", "vna-0", requiredLessons.dc[0]!]);
  const lab = (
    <LabPrerequisiteGate>
      <div>Learned lab</div>
    </LabPrerequisiteGate>
  );
  const view = renderAt("/workspace/interactive-lab", lab);
  expect(screen.queryByText("Learned lab")).not.toBeInTheDocument();
  fireEvent.click(
    screen.getByRole("button", {
      name: /我已學習 DC 與 VNA，進入互動實驗室/,
    }),
  );
  expect(screen.getByText("Learned lab")).toBeInTheDocument();
  const stored = parseProgress(localStorage.getItem(progressKey) ?? "[]");
  expect(prerequisiteCounts(stored)).toEqual({ dc: 7, vna: 11 });
  expect(stored).toEqual(expect.arrayContaining(["quantum-2", "vna-0"]));
  expect(stored.length).toBe(new Set(stored).size);
  view.unmount();
  renderAt("/workspace/interactive-lab", lab);
  expect(screen.getByText("Learned lab")).toBeInTheDocument();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

it.each([false, true])(
  "opens the lab from the English equipment shortcut with prior completion = %s",
  (alreadyLearned) => {
    saveProgress(alreadyLearned ? Object.values(requiredLessons).flat() : []);
    renderAt(
      "/workspace/equipment?instrument=vna",
      <Routes>
        <Route
          path="/workspace/equipment"
          element={<LearnedLabAccess zh={false} />}
        />
        <Route
          path="/workspace/interactive-lab"
          element={
            <LabPrerequisiteGate>
              <div>Equipment to lab</div>
            </LabPrerequisiteGate>
          }
        />
      </Routes>,
    );
    fireEvent.click(
      screen.getByRole("button", {
        name: alreadyLearned
          ? /Enter Interactive Lab/
          : /I've learned DC and VNA/,
      }),
    );
    expect(screen.getByText("Equipment to lab")).toBeInTheDocument();
    expect(
      prerequisitesReady(parseProgress(localStorage.getItem(progressKey)!)),
    ).toBe(true);
  },
);
