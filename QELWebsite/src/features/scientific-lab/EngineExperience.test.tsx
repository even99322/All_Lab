import { afterEach, it, expect } from "vitest";
import { cleanup, fireEvent, screen, within } from "@testing-library/react";
import { renderAt } from "../../test/render";
import EngineExperience from "./EngineExperience";
afterEach(() => {
  cleanup();
  localStorage.clear();
});
it.each(["waveguide", "yig", "bandgap", "gse"] as const)(
  "%s remains usable and reproducible without WebGL",
  (id) => {
    renderAt(
      "/workspace/interactive-lab",
      <EngineExperience id={id} active={false} />,
    );
    expect(screen.getByText("物理計算仍可使用。")).toBeVisible();
    expect(
      screen.getByRole("region", { name: "理論與參考文獻" }),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: "匯出 CSV" })).toBeNull();
    const root = document.querySelector(`[data-scene="${id}"]`)!;
    fireEvent.click(screen.getByRole("button", { name: "重設相機" }));
    expect(root).toHaveAttribute("data-revision", "0");
    fireEvent.click(screen.getByRole("button", { name: "暫停" }));
    expect(root).toHaveAttribute("data-revision", "0");
    fireEvent.change(screen.getByRole("combobox", { name: "教學情境" }), {
      target: { value: "1" },
    });
    expect(root).toHaveAttribute("data-revision", "1");
    expect(
      root.querySelectorAll('[data-revision="1"]').length,
    ).toBeGreaterThanOrEqual(4);
  },
);
it.each(["en", "zh-TW"] as const)(
  "advanced mode provides actual plots, export and references: %s",
  (locale) => {
    localStorage.setItem("qel-language", locale);
    renderAt(
      "/workspace/interactive-lab",
      <EngineExperience id="gse" mode="advanced" active={false} />,
    );
    expect(
      screen.getByRole("button", {
        name: locale === "en" ? "Export CSV" : "匯出 CSV",
      }),
    ).toBeVisible();
    fireEvent.change(
      screen.getByRole("combobox", {
        name: locale === "en" ? "Scientific plot" : "科學圖表",
      }),
      { target: { value: "1" } },
    );
    expect(document.querySelector('[data-curve="shift"]')).not.toBeNull();
    expect(screen.getByText("FR")).toBeVisible();
    expect(
      within(
        screen.getByRole("region", {
          name: locale === "en" ? "Theory & References" : "理論與參考文獻",
        }),
      ).getAllByRole("link"),
    ).toHaveLength(2);
  },
);
it("invalid numeric edit retains valid state; phase and physical distance stay linked", () => {
  renderAt(
    "/workspace/interactive-lab",
    <EngineExperience id="gse" active={false} />,
  );
  const r = () =>
    document.querySelector("[data-scene=gse]")!.getAttribute("data-revision");
  fireEvent.change(screen.getByRole("spinbutton", { name: /頻率/ }), {
    target: { value: "-1" },
  });
  expect(screen.getByRole("alert")).toBeVisible();
  expect(r()).toBe("0");
  fireEvent.change(screen.getByRole("slider", { name: "傳播相位 φ slider" }), {
    target: { value: "120" },
  });
  expect(r()).toBe("1");
  expect(screen.getByRole("slider", { name: "耦合點間距 slider" })).toHaveValue(
    "10",
  );
});
