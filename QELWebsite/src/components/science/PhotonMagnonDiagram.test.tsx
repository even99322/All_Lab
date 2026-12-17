import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { PhotonMagnonDiagram } from "./PhotonMagnonDiagram";
afterEach(cleanup);
describe("photon–magnon reference diagram (coupled-mode model)", () => {
  it.each(["en", "zh-TW"] as const)(
    "shows a, m, J, Γ and all four loss channels in %s",
    (locale) => {
      const { container } = render(<PhotonMagnonDiagram locale={locale} />);
      expect(screen.getByRole("img")).toHaveAccessibleDescription(/Γ = √κγ/);
      expect(container.querySelectorAll('[data-mode="photon"]')).toHaveLength(
        1,
      );
      expect(container.querySelectorAll('[data-mode="magnon"]')).toHaveLength(
        1,
      );
      expect(
        container.querySelectorAll('[data-reservoir="waveguide"]'),
      ).toHaveLength(1);
      expect(container.querySelector('[data-boundary="mirror"]')).toBeNull();
      for (const coupling of ["coherent", "dissipative"])
        expect(
          container.querySelector(`[data-coupling="${coupling}"]`),
        ).not.toBeNull();
      for (const channel of [
        "photon-intrinsic",
        "magnon-intrinsic",
        "photon-external",
        "magnon-external",
      ])
        expect(
          container.querySelector(`[data-channel="${channel}"]`),
        ).not.toBeNull();
      for (const symbol of ["J", "Γ = √κγ", "β", "α", "κ", "γ"])
        expect(container.textContent).toContain(symbol);
    },
  );
  it("scopes marker and description IDs when both instances are present", () => {
    const { container } = render(
      <>
        <PhotonMagnonDiagram locale="en" />
        <PhotonMagnonDiagram locale="en" />
      </>,
    );
    const ids = Array.from(
      container.querySelectorAll("[id]"),
      (element) => element.id,
    );
    expect(new Set(ids).size).toBe(ids.length);
    for (const image of screen.getAllByRole("img")) {
      expect(
        container.querySelector(
          `[id="${image.getAttribute("aria-describedby")}"]`,
        ),
      ).not.toBeNull();
    }
  });
});
