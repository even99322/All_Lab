import { cleanup, fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderAt } from "../../test/render";
import { InteractiveLabPage } from "./InteractiveLabPage";
vi.mock("./LabScene", () => ({
  LabScene: () => <div data-testid="lab-scene" />,
}));
afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.useRealTimers();
});
describe("interactive experiment operations", () => {
  it("switches between the theory studio and experiment without losing paired source or trace state", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/interactive-lab", <InteractiveLabPage />);
    await user.click(screen.getByRole("tab", { name: "DC" }));
    fireEvent.click(screen.getByText("四路 DC 總覽"));
    fireEvent.click(screen.getByText(/Trace 設定與比較/));
    const tabs = within(
      screen.getByRole("tablist", { name: "互動實驗室區域" }),
    ).getAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual([
      "物理原理01",
      "儀器操作02",
    ]);
    await user.click(screen.getByRole("button", { name: "DC 1 POWER" }));
    await user.click(screen.getByRole("button", { name: "新增 Trace" }));
    await user.click(screen.getByRole("tab", { name: /物理原理/ }));
    expect(
      await screen.findByRole(
        "heading",
        {
          name: "Transmission Dip Simulator",
        },
        { timeout: 5000 },
      ),
    ).toBeVisible();
    screen.getByRole("tab", { name: /物理原理/ }).focus();
    expect(screen.queryByRole("button", { name: "DC 1 POWER" })).toBeNull();
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: /儀器操作/ })).toHaveFocus();
    expect(screen.getByRole("button", { name: "DC 1 Power" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(document.querySelector("[data-trace-count]")).toHaveAttribute(
      "data-trace-count",
      "2",
    );
  }, 10000);
  it("adds all four formats on one plot, autoscales and removes a trace", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/interactive-lab", <InteractiveLabPage />);
    await user.click(screen.getByRole("tab", { name: "DC" }));
    fireEvent.click(screen.getByText("四路 DC 總覽"));
    fireEvent.click(screen.getByText(/Trace 設定與比較/));
    for (let i = 0; i < 3; i++)
      await user.click(screen.getByRole("button", { name: "新增 Trace" }));
    const plot = document.querySelector(".il-plot--overlay")!;
    expect(plot).toHaveAttribute("data-format-count", "4");
    expect(plot.querySelectorAll("path[data-series-id]")).toHaveLength(4);
    const before = plot.getAttribute("data-range-db");
    await user.click(screen.getByRole("button", { name: "Auto Scale" }));
    expect(plot.getAttribute("data-range-db")).not.toBe(before);
    expect(plot.querySelector("[data-polar-grid]")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "刪除選取的 Trace" }));
    expect(plot).toHaveAttribute("data-trace-count", "3");
  }, 10000);
  it("exposes four independent DC sources, two XYZ sample selections and the open right boundary", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/interactive-lab", <InteractiveLabPage />);
    await user.click(screen.getByRole("tab", { name: "DC" }));
    fireEvent.click(screen.getByText("四路 DC 總覽"));
    fireEvent.click(screen.getByText(/Trace 設定與比較/));
    expect(document.querySelectorAll("[data-dc]")).toHaveLength(4);
    expect(document.querySelector(".il-gs-key--cue")).toBeNull();
    expect(screen.queryByText(/每組上下鍵對應/)).toBeNull();
    expect(
      screen
        .getByRole("group", { name: "選擇連動組" })
        .querySelectorAll("button"),
    ).toHaveLength(2);
    expect(screen.getByText(/右端開路 \/ MIRROR/)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "DC 4 Output" }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "XYZ" }));
    await user.click(screen.getByRole("button", { name: "YIG 2 · 入射端" }));
    const height = screen.getByRole("slider", { name: "YIG 2 Z · 離板高度" });
    fireEvent.change(height, { target: { value: "90" } });
    expect(height).toHaveValue("90");
    await user.click(screen.getByRole("button", { name: "YIG 1 · 鏡面端" }));
    expect(
      screen.getByRole("slider", { name: "YIG 1 Z · 離板高度" }),
    ).toHaveValue("20");
  });
  it("practices Power / Range / Output / REMOTE / ESC using the GS200 front without jumping a target", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/interactive-lab", <InteractiveLabPage />);
    await user.click(screen.getByRole("tab", { name: "DC" }));
    fireEvent.click(screen.getByText("四路 DC 總覽"));
    fireEvent.click(screen.getByText(/Trace 設定與比較/));
    await user.click(screen.getByRole("button", { name: "DC 1 POWER" }));
    for (let i = 0; i < 3; i++)
      await user.click(screen.getByRole("button", { name: "DC 1 RANGE ▲" }));
    await user.click(screen.getByRole("button", { name: "DC 1 OUTPUT" }));
    await user.click(screen.getByRole("button", { name: "DC 1 3 ▲" }));
    expect(screen.getByLabelText("DC 1 目前電流")).toHaveTextContent("1.000");
    expect(screen.getByLabelText("DC 2 目前電流")).toHaveTextContent("1.000");
    expect(screen.getByLabelText("DC 3 目前電流")).toHaveTextContent("0.000");
    await user.click(screen.getByRole("button", { name: "DC 1 OUTPUT" }));
    expect(screen.getAllByText(/先逐步降回 0/).length).toBeGreaterThan(0);
    fireEvent.change(
      screen.getByRole("spinbutton", { name: "目標電流 / mA" }),
      { target: { value: "100" } },
    );
    expect(screen.getByLabelText("DC 1 目前電流")).toHaveTextContent("1.000");
    await user.click(screen.getByRole("button", { name: /模擬軟體接管/ }));
    await user.click(screen.getByRole("button", { name: "DC 1 3 ▲" }));
    expect(
      screen.getAllByText(/REMOTE：面板調整鍵鎖住/).length,
    ).toBeGreaterThan(0);
    await user.click(screen.getByRole("button", { name: "DC 1 ESC" }));
    expect(screen.getByLabelText("DC 1 目前電流")).toHaveTextContent("1.000");
    expect(screen.getByRole("button", { name: "DC 1 Output" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  }, 10000);
  it("retains held acquisition while adjusting XYZ beside the shared response", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/interactive-lab", <InteractiveLabPage />);
    await user.click(screen.getByRole("tab", { name: "DC" }));
    fireEvent.click(screen.getByText("四路 DC 總覽"));
    const controls = screen.getByRole("region", { name: /實驗控制區/ });
    const monitor = document.querySelector(".il-response")!;
    expect(controls.contains(monitor)).toBe(false);
    expect(monitor.querySelectorAll(".il-plot")).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "DC 1 POWER" }));
    for (let i = 0; i < 3; i++)
      await user.click(screen.getByRole("button", { name: "DC 1 RANGE ▲" }));
    await user.click(screen.getByRole("button", { name: "DC 1 OUTPUT" }));
    await user.click(screen.getByRole("button", { name: "DC 1 3 ▲" }));
    await user.click(screen.getByRole("tab", { name: "掃頻" }));
    await user.click(screen.getByRole("button", { name: "找到兩顆的頻率" }));
    const path = () =>
      monitor.querySelector("path[data-series-id]")!.getAttribute("d");
    const acquired = path();
    await user.click(screen.getByRole("button", { name: "保留曲線" }));
    await user.click(screen.getByRole("tab", { name: "XYZ" }));
    fireEvent.change(
      screen.getByRole("slider", { name: "YIG 1 Y · 前後移動" }),
      { target: { value: "100" } },
    );
    expect(path()).toBe(acquired);
    await user.click(screen.getByRole("button", { name: "連續掃描" }));
    expect(path()).not.toBe(acquired);
  });
  it("rejects reversed frequency windows and compares immutable A/B traces", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/interactive-lab", <InteractiveLabPage />);
    await user.click(screen.getByRole("tab", { name: "DC" }));
    fireEvent.click(screen.getByText("四路 DC 總覽"));
    fireEvent.click(screen.getByText(/Trace 設定與比較/));
    await user.click(screen.getByRole("tab", { name: "掃頻" }));
    const start = screen.getByRole("spinbutton", { name: "Start / GHz" });
    fireEvent.change(start, { target: { value: "6" } });
    await user.click(screen.getByRole("button", { name: "套用掃頻範圍" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Start 必須小於 Stop");
    await user.click(screen.getByRole("tab", { name: "掃頻" }));
    await user.click(screen.getByRole("button", { name: "找到兩顆的頻率" }));
    expect(screen.queryByRole("alert")).toBeNull();
    await user.click(screen.getByRole("button", { name: "保存比較曲線" }));
    expect(document.querySelector("[data-trace-count]")).toHaveAttribute(
      "data-trace-count",
      "2",
    );
    await user.click(screen.getByRole("button", { name: "保存比較曲線" }));
    expect(document.querySelector("[data-trace-count]")).toHaveAttribute(
      "data-trace-count",
      "3",
    );
    await user.click(screen.getByRole("button", { name: "Phase" }));
    expect(
      screen.getByRole("img", { name: "S21 · 多 Trace 疊圖" }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "清除比較" }));
    expect(document.querySelector("[data-trace-count]")).toHaveAttribute(
      "data-trace-count",
      "1",
    );
  });
  it("enlarges the working DC panel and returns with its source and draft intact", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/interactive-lab", <InteractiveLabPage />);
    await user.click(screen.getByRole("tab", { name: "DC" }));
    const trigger = screen.getByRole("button", { name: "放大 DC 面板" });
    await user.click(trigger);
    const dialog = screen.getByRole("dialog", { name: "GS200 控制面板" });
    expect(document.body.style.overflow).toBe("hidden");
    await user.click(
      within(dialog).getByRole("button", { name: "DC 1 POWER" }),
    );
    fireEvent.change(
      within(dialog).getByRole("spinbutton", { name: "目標電流 / mA" }),
      { target: { value: "0.5" } },
    );
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(trigger).toHaveFocus();
    expect(
      screen.getByRole("spinbutton", { name: "目標電流 / mA" }),
    ).toHaveValue(0.5);
    expect(
      document.querySelector(".il-dc-console [data-dc-face='1']"),
    ).toHaveAttribute("data-power", "true");
    expect(document.body.style.overflow).not.toBe("hidden");
    await user.click(screen.getByRole("tab", { name: "XYZ" }));
    await user.click(screen.getByRole("tab", { name: "DC" }));
    expect(
      screen.getByRole("spinbutton", { name: "目標電流 / mA" }),
    ).toHaveValue(0.5);
  });
  it("shares traces, memories and scale in the enlarged graph and traps focus around visible controls", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/interactive-lab", <InteractiveLabPage />);
    const trigger = screen.getByRole("button", { name: "放大曲線" });
    await user.click(trigger);
    const dialog = screen.getByRole("dialog", { name: "VNA / S21" });
    const close = within(dialog).getByRole("button", { name: "返回操作區" });
    expect(close).toHaveFocus();
    await user.keyboard("{Shift>}{Tab}{/Shift}");
    expect(dialog.querySelector("summary")).toHaveFocus();
    await user.click(within(dialog).getByText(/Trace 設定與比較/));
    for (let i = 0; i < 3; i++)
      await user.click(
        within(dialog).getByRole("button", { name: "新增 Trace" }),
      );
    await user.click(
      within(dialog).getByRole("button", { name: "保存比較曲線" }),
    );
    await user.click(
      within(dialog).getByRole("button", { name: "Auto Scale" }),
    );
    const scale = dialog
      .querySelector("[data-range-db]")!
      .getAttribute("data-range-db");
    await user.keyboard("{Escape}");
    const plot = document.querySelector(".il-response .il-plot")!;
    expect(plot).toHaveAttribute("data-trace-count", "5");
    expect(plot).toHaveAttribute("data-format-count", "4");
    expect(plot).toHaveAttribute("data-range-db", scale);
    expect(plot.querySelector("[data-series-source='A']")).toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });
});
