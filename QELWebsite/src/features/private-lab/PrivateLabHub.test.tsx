import { afterEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  screen,
  within,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderAt } from "../../test/render";
import PrivateLabHub from "./PrivateLabHub";
// Load the real module before measuring state journeys; browser QA covers actual lazy loading.
import "../scientific-lab/EngineExperience";
import "../ep-lab/EpExperience";
import "../topic-lab/BandgapExperience";
import "../topic-lab/GseExperience";
import "../topic-lab/BicExperience";
// jsdom has no 2D canvas; the EP animation then draws nothing (browser QA covers it).
HTMLCanvasElement.prototype.getContext = vi.fn(
  () => null,
) as unknown as HTMLCanvasElement["getContext"];
vi.mock("../interactive-lab/LabScene", () => ({
  LabScene: () => <div data-testid="lab-scene" />,
}));
afterEach(() => {
  cleanup();
  localStorage.clear();
});
/** The original CPA tool now sits inside EP › Measurement simulation. */
async function openCpaInsideEp() {
  await screen.findByRole("heading", { name: "EP" }, { timeout: 5000 });
  fireEvent.click(screen.getByRole("button", { name: /動手計算/ }));
  fireEvent.click(
    screen.getByText("先備知識：單一共振器的相干完美吸收（CPA）"),
  );
  await screen.findByRole("heading", { name: "當波動同相。" });
}
it.each([
  ["Waveguide", "waveguide", "engine"],
  ["YIG", "yig", "engine"],
  ["Bandgap", "bandgap", "topic"],
  ["GSE", "gse", "topic"],
  ["BIC", "bic", "topic"],
] as const)(
  "basic/advanced CPA state inside EP survives the operable %s scene",
  async (name, id, kind) => {
    renderAt(
      "/workspace/interactive-lab?area=theory&scene=cpa",
      <PrivateLabHub />,
    );
    await openCpaInsideEp();
    expect(screen.queryByRole("region", { name: "進階計算工具" })).toBeNull();
    fireEvent.change(
      screen.getByRole("slider", { name: "Relative phase / 相對相位 slider" }),
      { target: { value: "90" } },
    );
    expect(document.querySelector("[data-cpa-absorption]")).toHaveTextContent(
      "50.00",
    );
    fireEvent.click(screen.getByRole("button", { name: "顯示進階細節" }));
    expect(screen.getByRole("region", { name: "進階計算工具" })).toBeVisible();
    const buttons = within(screen.getByRole("group", { name: "理論主題" }));
    if (id === "yig") {
      fireEvent.click(
        buttons.getByRole("button", { name: /^Waveguide & YIG/ }),
      );
      fireEvent.click(screen.getByRole("button", { name: name }));
    } else
      fireEvent.click(
        buttons.getByRole("button", { name: new RegExp(`^${name}`) }),
      );
    if (kind === "engine") {
      await waitFor(() =>
        expect(document.querySelector(`[data-scene="${id}"]`)).not.toBeNull(),
      );
      expect(document.querySelector(`[data-scene="${id}"]`)).toBeVisible();
      expect(
        screen.getByRole("region", { name: "理論與參考文獻" }),
      ).toBeVisible();
    } else {
      expect(
        await screen.findByRole(
          "heading",
          { level: 2, name: name },
          // First open computes the Bandgap bound state; allow for slow CI.
          { timeout: 5000 },
        ),
      ).toBeVisible();
      expect(
        screen.getByRole("heading", { name: "動畫背後的模型" }),
      ).toBeVisible();
    }
    fireEvent.click(buttons.getByRole("button", { name: "EP 例外點" }));
    expect(document.querySelector("[data-cpa-absorption]")).toHaveTextContent(
      "50.00",
    );
    expect(screen.getByRole("region", { name: "進階計算工具" })).toBeVisible();
  },
  15000,
);
it("preserves the original experiment and its DC/trace state across the two areas", async () => {
  const user = userEvent.setup();
  renderAt("/workspace/interactive-lab?scene=practice", <PrivateLabHub />);
  await user.click(await screen.findByRole("tab", { name: "DC" }));
  fireEvent.click(screen.getByText("四路 DC 總覽"));
  fireEvent.click(screen.getByText(/Trace 設定與比較/));
  await user.click(screen.getByRole("button", { name: "DC 1 POWER" }));
  await user.click(screen.getByRole("button", { name: "新增 Trace" }));
  await user.click(screen.getByRole("tab", { name: /物理原理/ }));
  expect(
    await screen.findByRole("heading", { name: "Transmission Dip Simulator" }),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "EP 例外點" }));
  await openCpaInsideEp();
  fireEvent.change(
    screen.getByRole("slider", { name: "Relative phase / 相對相位 slider" }),
    { target: { value: "90" } },
  );
  await user.click(screen.getByRole("tab", { name: /儀器操作/ }));
  expect(screen.getByRole("button", { name: "DC 1 Power" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  expect(document.querySelector("[data-trace-count]")).toHaveAttribute(
    "data-trace-count",
    "2",
  );
  const theoryTab = screen.getByRole("tab", { name: /物理原理/ });
  screen.getByRole("tab", { name: /儀器操作/ }).focus();
  await user.keyboard("{ArrowLeft}");
  expect(theoryTab).toHaveFocus();
  expect(document.querySelector("[data-cpa-absorption]")).toHaveTextContent(
    "50.00",
  );
  expect(
    screen.getAllByRole("tablist", { name: "互動實驗室區域" }),
  ).toHaveLength(1);
}, 10000);
it("renders both spectrum and advanced scan with defined curve colors", async () => {
  renderAt("/workspace/interactive-lab?scene=cpa", <PrivateLabHub />);
  await openCpaInsideEp();
  expect(
    document.querySelector('[data-curve="absorption"]')?.getAttribute("style"),
  ).toMatch(/stroke: #[0-9a-f]{6}/);
  fireEvent.click(screen.getByRole("button", { name: "顯示進階細節" }));
  expect(
    document
      .querySelector('[data-curve="parameter-absorption"]')
      ?.getAttribute("style"),
  ).toMatch(/stroke: #[0-9a-f]{6}/);
});
it.each(["zh-TW", "en"] as const)(
  "keeps the six theory topics in the requested order and reuses both original tools: %s",
  async (locale) => {
    localStorage.setItem("qel-language", locale);
    renderAt("/workspace/interactive-lab?area=theory", <PrivateLabHub />);
    const group = await screen.findByRole("group", {
      name: locale === "zh-TW" ? "理論主題" : "Theory topics",
    });
    const buttons = within(group).getAllByRole("button");
    expect(buttons.map((b) => b.querySelector("span")?.textContent)).toEqual([
      locale === "zh-TW" ? "參數定義" : "Parameter Definitions",
      "Waveguide & YIG",
      "EP",
      "BIC",
      "Bandgap",
      "GSE",
    ]);
    expect(buttons[0]).toHaveAttribute("aria-pressed", "true");
    expect(
      await screen.findByRole("heading", {
        name: "Transmission Dip Simulator",
      }),
    ).toBeVisible();
    const discovery = screen.getByRole("button", {
      name: /Physics Discovery Lab/,
    });
    fireEvent.click(discovery);
    expect(
      await screen.findByRole("heading", { name: "Physics Discovery Lab" }),
    ).toBeVisible();
    expect(
      screen.queryByRole("button", { name: /Virtual Experiment/ }),
    ).toBeNull();
  },
);

it("opens EP with its theory animation, step formulas and measurement simulator", async () => {
  renderAt(
    "/workspace/interactive-lab?area=theory&scene=ep",
    <PrivateLabHub />,
  );
  expect(await screen.findByRole("heading", { name: "EP" })).toBeVisible();
  expect(
    screen.getByRole("heading", { name: "光子進去，為什麼出不來？" }),
  ).toBeVisible();
  const topics = screen.getByRole("group", { name: "理論主題" });
  expect(within(topics).getByText("入門")).toBeVisible();
  expect(within(topics).getByText("專題")).toBeVisible();
  const steps = within(screen.getByRole("list", { name: "動畫步驟" }));
  fireEvent.click(steps.getByRole("button", { name: /例外點：g = γm\/2/ }));
  expect(
    screen.getByRole("heading", { level: 4, name: "例外點：g = γm/2" }),
  ).toBeVisible();
  expect(document.querySelector(".ep-stage-text .katex")).not.toBeNull();
  expect(screen.getByRole("heading", { name: "動畫背後的模型" })).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: /動手計算/ }));
  expect(
    screen.getByRole("heading", { name: "雙埠相干吸收：找出例外點" }),
  ).toBeVisible();
  expect(screen.getByText(/未破缺/)).toBeVisible();
});

it.each([
  ["bandgap", "為什麼光過不去？", "能隙中放入 YIG：光被困住"],
  ["gse", "一顆 YIG，碰三次", "φ = 120°：互相抵消，YIG 變暗"],
  ["bic", "開放的波導，光怎麼會留下來？", "頻率相同：BIC，一半的光永遠留下"],
] as const)(
  "opens %s with steps, formulas and the original calculator",
  async (id, heading, stepTitle) => {
    renderAt(
      `/workspace/interactive-lab?area=theory&scene=${id}`,
      <PrivateLabHub />,
    );
    expect(await screen.findByRole("heading", { name: heading })).toBeVisible();
    const steps = within(screen.getByRole("list", { name: "動畫步驟" }));
    fireEvent.click(steps.getByRole("button", { name: new RegExp(stepTitle) }));
    expect(
      screen.getByRole("heading", { level: 4, name: stepTitle }),
    ).toBeVisible();
    expect(document.querySelector(".ep-stage-text .katex")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /動手計算/ }));
    if (id === "bic") {
      expect(
        screen.getByRole("heading", { name: "波導穿透頻譜與兩個模態的線寬" }),
      ).toBeVisible();
      return;
    }
    await waitFor(() =>
      expect(document.querySelector(`[data-scene="${id}"]`)).not.toBeNull(),
    );
    expect(document.querySelector(`[data-scene="${id}"]`)).toBeVisible();
  },
);
