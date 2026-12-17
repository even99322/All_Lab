import { afterEach, expect, it } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { InstrumentTroubleshooting } from "./InstrumentTroubleshooting";
import {
  findTroubleshooting,
  troubleshooting,
  lastResortGuidance,
} from "./troubleshooting";
import type { Instrument } from "./state";
import type { Lang } from "./content";
import { progressKey } from "./progress";
afterEach(() => {
  cleanup();
  localStorage.clear();
});
function Help({
  instrument = "dc",
  locale = "en",
}: {
  instrument?: Instrument;
  locale?: Lang;
}) {
  return (
    <MemoryRouter>
      <InstrumentTroubleshooting instrument={instrument} locale={locale} />
    </MemoryRouter>
  );
}
function openHelp(container: HTMLElement) {
  const details =
    container.querySelector<HTMLDetailsElement>(".instrument-help")!;
  fireEvent.click(details.querySelector("summary")!);
  expect(details.open).toBe(true);
  return details;
}
it("provides bilingual real-hardware checks with specific manufacturer references", () => {
  expect(Object.values(troubleshooting).flat()).toHaveLength(20);
  const ids = new Set<string>();
  for (const [instrument, issues] of Object.entries(troubleshooting))
    for (const issue of issues) {
      expect(ids.has(issue.id)).toBe(false);
      ids.add(issue.id);
      expect(issue.id.startsWith(instrument + "-")).toBe(true);
      expect("hardware" in issue).toBe(false);
      for (const locale of ["zh-TW", "en"] as const) {
        expect(issue.title[locale].length).toBeGreaterThan(5);
        expect(issue.steps.length).toBeGreaterThanOrEqual(2);
        expect(issue.steps.every((s) => s[locale].length > 10)).toBe(true);
        expect(JSON.stringify(issue)).not.toMatch(
          /本機練習|In this trainer|Start demo|示範觸發|200 mA.*30 V|To Device again/,
        );
      }
      const url = new URL(issue.reference.url);
      expect(url.protocol).toBe("https:");
      expect([
        "cdn.tmi.yokogawa.com",
        "scdn.rohde-schwarz.com",
        "docs.zhinst.com",
      ]).toContain(url.hostname);
    }
});
it("searches this instrument’s real symptoms in both languages and normalizes full-width input", () => {
  expect(findTroubleshooting("dc", "REMOTE").map((x) => x.id)).toEqual([
    "dc-remote",
  ]);
  expect(findTroubleshooting("dc", " ＲＥＭＯＴＥ ")).toEqual(
    findTroubleshooting("dc", "remote"),
  );
  expect(findTroubleshooting("vna", "overload").map((x) => x.id)).toEqual([
    "vna-overload",
  ]);
  expect(findTroubleshooting("quantum", "觸發").map((x) => x.id)).toEqual([
    "quantum-qa-timeout",
  ]);
  expect(findTroubleshooting("dc", "QA")).toEqual([]);
  expect(findTroubleshooting("quantum", " ")).toHaveLength(7);
});
it("starts collapsed and offers search, no-result recovery and clear without altering progress", async () => {
  const user = userEvent.setup();
  const { container } = render(<Help />);
  expect(
    container.querySelector<HTMLDetailsElement>(".instrument-help")!.open,
  ).toBe(false);
  openHelp(container);
  const input = screen.getByRole("searchbox");
  await user.type(input, "unknown-symptom");
  expect(screen.getByRole("status")).toHaveTextContent("0 matching problems");
  expect(screen.getByText(/No matching symptom/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Clear" }));
  expect(input).toHaveValue("");
  expect(screen.getByRole("status")).toHaveTextContent("6 matching problems");
  expect(localStorage.getItem(progressKey)).toBeNull();
});
it("resets only help navigation on instrument changes while retaining course progress", () => {
  const progress = '["dc-gs200-v2-0","vna-zna-v2-0","quantum-time-v1-0"]';
  localStorage.setItem(progressKey, progress);
  const { container, rerender } = render(<Help />);
  openHelp(container);
  fireEvent.change(screen.getByRole("searchbox"), {
    target: { value: "REMOTE" },
  });
  expect(container.querySelectorAll(".instrument-help-problem")).toHaveLength(
    1,
  );
  rerender(<Help instrument="quantum" />);
  expect(
    container.querySelector<HTMLDetailsElement>(".instrument-help")!.open,
  ).toBe(false);
  openHelp(container);
  expect(screen.getByRole("searchbox")).toHaveValue("");
  expect(container.querySelectorAll(".instrument-help-problem")).toHaveLength(
    7,
  );
  expect(localStorage.getItem(progressKey)).toBe(progress);
});
it("retains the open real-instrument answer and query when switching language", () => {
  const { container, rerender } = render(<Help instrument="vna" />);
  openHelp(container);
  fireEvent.change(screen.getByRole("searchbox"), {
    target: { value: "Cal Off" },
  });
  const problem = container.querySelector<HTMLDetailsElement>(
    ".instrument-help-problem",
  )!;
  fireEvent.click(problem.querySelector("summary")!);
  rerender(<Help instrument="vna" locale="zh-TW" />);
  expect(
    container.querySelector<HTMLDetailsElement>(".instrument-help")!.open,
  ).toBe(true);
  expect(
    container.querySelector<HTMLDetailsElement>(".instrument-help-problem")!
      .open,
  ).toBe(true);
  expect(screen.getByRole("searchbox")).toHaveValue("Cal Off");
  expect(
    screen.getByRole("heading", { name: "手冊建議的處理方法" }),
  ).toBeInTheDocument();
  expect(
    screen.getByText(/Cal int 表示插值，不等於硬體故障/),
  ).toBeInTheDocument();
  expect(screen.queryByText("本機練習")).not.toBeInTheDocument();
});
it("links real calibration checks to the existing library and the cited manual chapter", () => {
  const { container } = render(<Help instrument="vna" />);
  openHelp(container);
  fireEvent.change(screen.getByRole("searchbox"), {
    target: { value: "Cal Off" },
  });
  const problem = container.querySelector<HTMLDetailsElement>(
    ".instrument-help-problem",
  )!;
  fireEvent.click(problem.querySelector("summary")!);
  expect(
    screen.getByRole("link", { name: /Open calibration video library/ }),
  ).toHaveAttribute("href", "/workspace/videos");
  const manual = within(problem).getByRole("link", {
    name: /Manufacturer manual/,
  });
  expect(manual).toHaveAttribute("href", expect.stringContaining("#page=211"));
  expect(manual).toHaveAttribute("target", "_blank");
  expect(manual).toHaveAttribute("rel", "noopener noreferrer");
});
it("covers actual error recovery rather than browser simulation validation", () => {
  const text = (inst: Instrument, id: string) =>
    troubleshooting[inst]
      .find((x) => x.id === id)!
      .steps.map((x) => x.en)
      .join(" ");
  expect(text("dc", "dc-reading")).toContain("60 minutes warm-up");
  expect(text("vna", "vna-overload")).toContain("RF input level");
  expect(text("vna", "vna-reference")).toContain("reference frequency");
  expect(text("quantum", "quantum-labone")).toContain("Data Server");
  expect(text("quantum", "quantum-qa-timeout")).toContain("Length × Averages");
  expect(lastResortGuidance.dc?.caution.en).toContain("OUTPUT on");
  expect(lastResortGuidance.vna?.condition.en).toContain(
    "all displays are frozen",
  );
  expect(lastResortGuidance.quantum).toBeUndefined();
});
it("keeps the last resort after normal checks even when a symptom search has no result", () => {
  const { container } = render(<Help instrument="vna" />);
  openHelp(container);
  fireEvent.change(screen.getByRole("searchbox"), {
    target: { value: "unknown-symptom" },
  });
  expect(container.querySelectorAll(".instrument-help-problem")).toHaveLength(
    0,
  );
  const note = screen.getByRole("complementary", {
    name: "Real-hardware last resort",
  });
  expect(note).toHaveTextContent(
    "last resort when normal options are exhausted",
  );
  expect(within(note).queryByRole("button")).not.toBeInTheDocument();
  const list = container.querySelector(".instrument-help-list")!;
  expect(
    list.compareDocumentPosition(note) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
});
