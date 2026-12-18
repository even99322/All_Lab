import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderAt } from "../../test/render";
import { HomePage } from "../../pages/public/HomePage";

describe("home page slides", () => {
  it("offers previous / next controls, one dot per section and a hint", async () => {
    renderAt("/", <HomePage />);
    const nav = screen.getByRole("navigation", {
      name: /Home slides|首頁換頁/,
    });
    expect(
      within(nav).getByRole("button", { name: /Previous slide|上一頁/ }),
    ).toBeDisabled();
    expect(
      within(nav).getByRole("button", { name: /Next slide|下一頁/ }),
    ).toBeVisible();
    expect(await within(nav).findAllByRole("listitem")).toHaveLength(5);
    expect(
      within(nav).getByText(/Wheel, arrow keys or tap|滾輪、方向鍵或點按換頁/),
    ).toBeVisible();
  });
  it("numbers the research sub-chapters with Roman numerals", () => {
    const { container } = renderAt("/", <HomePage />);
    const marks = [
      ...container.querySelectorAll(".home-research li > span"),
    ].map((s) => s.textContent);
    expect(marks.slice(0, 4)).toEqual(["I", "II", "III", "IV"]);
  });
});
