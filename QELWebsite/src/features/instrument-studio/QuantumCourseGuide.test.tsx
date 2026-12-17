import { useReducer } from "react";
import { MemoryRouter } from "react-router-dom";
import {
  render,
  screen,
  fireEvent,
  cleanup,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";
import { QuantumPanel } from "./EquipmentStudioPage";
import { initialQuantum, quantumReducer } from "./state";
import { saveProgress, progressKey } from "./progress";
function Harness({ zh = false }: { zh?: boolean }) {
  const [state, dispatch] = useReducer(quantumReducer, initialQuantum);
  return (
    <MemoryRouter>
      <QuantumPanel
        state={state}
        dispatch={dispatch}
        locale={zh ? "zh-TW" : "en"}
      />
    </MemoryRouter>
  );
}
afterEach(() => {
  cleanup();
  saveProgress([]);
});
function selectLesson(name: RegExp) {
  const guide = screen.getByRole("region", {
    name: "Time Domain operation course",
  });
  fireEvent.click(within(guide).getByText("All lessons and references"));
  fireEvent.click(within(guide).getByRole("button", { name }));
  return guide;
}
it("keeps the course mounted across QA/SG changes and records only the completed lesson", () => {
  saveProgress(["dc-gs200-v2-0", "quantum-0"]);
  render(<Harness />);
  const guide = screen.getByRole("region", {
    name: "Time Domain operation course",
  });
  fireEvent.click(screen.getByRole("button", { name: "Start demo" }));
  expect(guide).toHaveAttribute("data-task", "1");
  fireEvent.click(screen.getByRole("button", { name: /QA Quantum Analyzer/ }));
  expect(guide).toHaveAttribute("data-task", "2");
  fireEvent.click(screen.getByRole("button", { name: /SG Signal Generator/ }));
  expect(guide).toHaveAttribute("data-task", "3");
  expect(JSON.parse(localStorage.getItem(progressKey)!)).toEqual([
    "dc-gs200-v2-0",
    "quantum-0",
    "quantum-time-v1-0",
  ]);
});
it("supports real keyboard Enter even without changing the current value and rejects an invalid center", async () => {
  const user = userEvent.setup();
  render(<Harness />);
  const guide = selectLesson(/^2\./);
  const center = screen.getByRole("spinbutton", { name: "Center Frequency" });
  await user.clear(center);
  await user.type(center, "6.1{Enter}");
  expect(guide).toHaveAttribute("data-task", "0");
  await user.clear(center);
  await user.type(center, "6{Enter}");
  expect(guide).toHaveAttribute("data-task", "1");
  const offset = screen.getByRole("spinbutton", { name: "Digital Offset" });
  await user.clear(offset);
  await user.type(offset, "0{Enter}");
  expect(guide).toHaveAttribute("data-task", "2");
});
it("offers a working confirmation for an already-selected dropdown value", () => {
  render(<Harness />);
  const guide = selectLesson(/^3\./);
  fireEvent.click(screen.getByRole("button", { name: "AWG" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Teaching waveform confirm" }),
  );
  expect(guide).toHaveAttribute("data-task", "1");
  expect(
    screen
      .getByRole("spinbutton", { name: "Amplitude (normalized)" })
      .closest("form"),
  ).toHaveClass("is-course-target");
});
it("guides an exploring learner back to the required channel without awarding progress", () => {
  render(<Harness />);
  const guide = selectLesson(/^2\./);
  fireEvent.click(screen.getByRole("button", { name: /QA Quantum Analyzer/ }));
  expect(within(guide).getByText("First return to SG.")).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: /SG Signal Generator/ }),
  ).toHaveClass("is-course-target");
  expect(guide).toHaveAttribute("data-task", "0");
  fireEvent.click(screen.getByRole("button", { name: /SG Signal Generator/ }));
  expect(
    screen
      .getByRole("spinbutton", { name: "Center Frequency" })
      .closest("form"),
  ).toHaveClass("is-course-target");
});
it("lesson selection loads an explicit starting setup without awarding practice", () => {
  render(<Harness />);
  const guide = selectLesson(/^7\./);
  expect(guide).toHaveAttribute("data-task", "0");
  expect(
    screen.getByRole("button", { name: /QA Quantum Analyzer/ }),
  ).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByText("0 / 9 completed")).toBeInTheDocument();
  expect(localStorage.getItem(progressKey) ?? "[]").not.toContain(
    "quantum-time-v1",
  );
  expect(
    within(guide).getByRole("link", { name: /Manufacturer guide/ }),
  ).toHaveAttribute(
    "href",
    "https://docs.zhinst.com/shfqc_user_manual/functional_description/qa_result_tab.html",
  );
});
it("includes Chinese instructions and manufacturer links without external file or device actions", () => {
  render(<Harness zh />);
  const guide = screen.getByRole("region", { name: "Time Domain 操作教學" });
  expect(within(guide).getByText("按「啟動示範」。")).toBeInTheDocument();
  fireEvent.click(within(guide).getByText("所有教學項目與參考"));
  expect(
    within(guide).getByText(/本機進度不等於實機操作認證/),
  ).toBeInTheDocument();
});
