import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderAt } from "../../test/render";
import { routePaths } from "../../routes/routeDefinitions";
import { translate } from "../../i18n/translate";
import { thesisUrl } from "./config/copy";
afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});
describe("public experimental setup", () => {
  it("opens an instrument from the accessible index, translates its role and returns to the overview", async () => {
    const user = userEvent.setup();
    renderAt(routePaths.experimentalSetup);
    const region = await screen.findByRole(
      "region",
      { name: "實驗室儀器" },
      { timeout: 5000 },
    );
    expect(
      within(region)
        .getByRole("navigation", { name: "實驗室儀器" })
        .querySelectorAll("button"),
    ).toHaveLength(8);
    expect(
      within(region).getByRole("img", { name: "Code Generator 人物照片 1" }),
    ).toHaveAttribute("src", "/people/code-generator-1.png");
    expect(
      within(region).getAllByRole("img", { name: /Code Generator.*圖片待補/ }),
    ).toHaveLength(1);
    expect(
      within(region).getByRole("img", { name: "Code Generator 圖像 3" }),
    ).toHaveAttribute("src", "/people/code-generator-3.png");
    await user.click(
      within(region).getByRole("button", { name: "量子控制器 · SHFQC" }),
    );
    const detail = await screen.findByRole("complementary", {
      name: "儀器介紹",
    });
    expect(
      within(detail).getByRole("heading", { name: "量子控制器" }),
    ).toHaveFocus();
    expect(
      within(detail).getByRole("heading", { name: "作用與用途" }),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(
      screen.getByRole("heading", { name: "Quantum Controller" }),
    ).toBeVisible();
    expect(
      screen.getByRole("heading", { name: "Role and applications" }),
    ).toBeVisible();
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Choose an instrument" }),
      "dc-source",
    );
    expect(screen.getByRole("heading", { name: "DC Source" })).toBeVisible();
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Choose an instrument" }),
      "code-generator",
    );
    const people = screen.getByRole("complementary", {
      name: "Code Generator",
    });
    expect(
      within(people).getByRole("heading", { name: "Code Generator" }),
    ).toHaveFocus();
    expect(people.querySelectorAll(".media-slot")).toHaveLength(3);
    expect(
      within(people).getAllByRole("img", { name: /Image pending/ }),
    ).toHaveLength(1);
    expect(
      within(people).queryByRole("button", { name: "Pause rotation" }),
    ).not.toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(
      screen.queryByRole("complementary", { name: "Instrument details" }),
    ).not.toBeInTheDocument();
    expect(document.querySelector("[data-detail-yig]")).toBeNull();
    expect(screen.queryByText("走近核心結構。")).not.toBeInTheDocument();
  });
  it("loads without authentication and provides a usable WebGL fallback", async () => {
    renderAt(routePaths.experimentalSetup);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: translate("setup.title", "zh-TW"),
      }),
    ).toBeVisible();
    expect(
      screen.getByText(translate("setup.unavailable", "zh-TW")),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: translate("setup.explore", "zh-TW") }),
    ).toBeDisabled();
    expect(
      screen.queryByText(translate("workspace.authNotice", "zh-TW")),
    ).not.toBeInTheDocument();
    const rail = screen.getByRole("navigation", {
      name: translate("setup.stageNavigation", "zh-TW"),
    });
    expect(within(rail).getAllByRole("button")).toHaveLength(7);
  });
  it("supports keyboard stage selection and preserves that stage when language changes", async () => {
    const user = userEvent.setup();
    renderAt(routePaths.experimentalSetup);
    const rail = await screen.findByRole("navigation", {
      name: translate("setup.stageNavigation", "zh-TW"),
    });
    const button = within(rail).getAllByRole("button")[3]!;
    button.focus();
    await user.keyboard("{Enter}");
    expect(button).toHaveAttribute("aria-current", "step");
    expect(
      screen.getByRole("heading", {
        name: translate("setup.explodedTitle", "zh-TW"),
      }),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(
      screen.getByRole("heading", { level: 1, name: "Experimental setup" }),
    ).toBeVisible();
    expect(
      screen.getByRole("heading", {
        name: translate("setup.explodedTitle", "en"),
      }),
    ).toBeVisible();
    expect(document.documentElement.lang).toBe("en");
  });
  it("makes labels and component explanations operable, and resets the selected view", async () => {
    const user = userEvent.setup();
    renderAt(routePaths.experimentalSetup);
    const labels = await screen.findByRole("button", {
      name: translate("setup.labels", "zh-TW"),
    });
    expect(labels).toHaveAttribute("aria-pressed", "false");
    await user.click(labels);
    expect(labels).toHaveAttribute("aria-pressed", "true");
    await user.click(
      screen.getByRole("button", { name: translate("setup.inspect", "zh-TW") }),
    );
    const parts = screen.getByRole("region", {
      name: translate("setup.partNavigation", "zh-TW"),
    });
    await user.click(
      within(parts).getByRole("button", {
        name: new RegExp(translate("setup.yigPartTitle", "zh-TW")),
      }),
    );
    expect(
      screen.getByRole("heading", {
        name: translate("setup.yigTitle", "zh-TW"),
      }),
    ).toBeVisible();
    expect(screen.getByRole("dialog")).toBeVisible();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: translate("setup.reset", "zh-TW") }),
    );
    expect(
      screen.getByRole("heading", {
        name: translate("setup.overviewTitle", "zh-TW"),
      }),
    ).toBeVisible();
  });
  it("explains and navigates the sample holder independently of the waveguide", async () => {
    const user = userEvent.setup();
    renderAt(routePaths.experimentalSetup);
    await user.click(
      await screen.findByRole("button", {
        name: translate("setup.inspect", "zh-TW"),
      }),
    );
    const parts = await screen.findByRole("region", {
      name: translate("setup.partNavigation", "zh-TW"),
    });
    await user.click(
      within(parts).getByRole("button", {
        name: new RegExp(translate("setup.holderTitle", "zh-TW")),
      }),
    );
    expect(
      screen.getByRole("heading", {
        name: translate("setup.assemblyTitle", "zh-TW"),
      }),
    ).toBeVisible();
    expect(
      screen.getByRole("heading", {
        name: translate("setup.holderTitle", "zh-TW"),
      }),
    ).toBeVisible();
    expect(
      within(screen.getByRole("dialog")).getByText(
        translate("setup.holderBody", "zh-TW"),
      ),
    ).toBeVisible();
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "English" }));
    await user.click(
      screen.getByRole("button", { name: translate("setup.inspect", "en") }),
    );
    expect(
      screen.getByRole("heading", {
        name: translate("setup.holderTitle", "en"),
      }),
    ).toBeVisible();
  });
  it("keeps component details out of the stage until requested and restores focus after Escape", async () => {
    const user = userEvent.setup();
    renderAt(routePaths.experimentalSetup);
    const trigger = await screen.findByRole("button", {
      name: translate("setup.inspect", "zh-TW"),
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    trigger.focus();
    await user.keyboard("{Enter}");
    const dialog = screen.getByRole("dialog", {
      name: translate("setup.selected", "zh-TW"),
    });
    expect(dialog).toBeVisible();
    const close = within(dialog).getByRole("button", {
      name: translate("setup.closeDetails", "zh-TW"),
    });
    expect(close).toHaveFocus();
    await user.keyboard("{Shift>}{Tab}{/Shift}");
    expect(dialog.contains(document.activeElement)).toBe(true);
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });
  it("connects the quantum-experiment goal to the verified doctoral-thesis source", async () => {
    renderAt(routePaths.experimentalSetup);
    expect(
      await screen.findByRole("heading", {
        name: translate("setup.conclusionTitle", "zh-TW"),
      }),
    ).toBeVisible();
    const thesis = screen.getByRole("link", {
      name: translate("setup.thesisAction", "zh-TW"),
    });
    expect(thesis).toHaveAttribute("href", thesisUrl);
    expect(thesis).toHaveAttribute("rel", "noopener noreferrer");
    expect(
      screen.getByText(translate("setup.conclusionNote", "zh-TW")),
    ).toBeVisible();
    expect(
      screen.getByText(translate("setup.thesisNote", "zh-TW")),
    ).toBeVisible();
  });
});
