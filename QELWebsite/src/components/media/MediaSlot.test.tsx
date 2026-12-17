import { fireEvent, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { renderAt } from "../../test/render";
import { MediaSlot } from "./MediaSlot";
import type { MediaSlotSpec } from "../../content/schema/content";

const imageSpec: MediaSlotSpec = {
  id: "publication-figure",
  ratio: "landscape",
  fit: "contain",
  image: {
    src: "/media/paper-figure.png",
    alt: {
      "zh-TW": "研究圖像替代文字",
      en: "Research figure alternative text",
    },
    fit: "cover",
  },
  caption: {
    "zh-TW": "經核准的研究圖像說明",
    en: "Approved research figure caption",
  },
};

afterEach(() => {
  window.localStorage.clear();
});

describe("MediaSlot", () => {
  it("uses the active language for image alt text and figure captions", () => {
    window.localStorage.setItem("qel-language", "en");
    const { container } = renderAt(
      "/",
      <MediaSlot spec={imageSpec} label="Research figure" />,
    );

    expect(
      screen.getByRole("img", { name: "Research figure alternative text" }),
    ).toHaveAttribute("loading", "lazy");
    expect(
      screen.getByText("Approved research figure caption"),
    ).toBeInTheDocument();
    expect(container.querySelector("figure")).toHaveClass(
      "media-slot--landscape",
    );
    expect(container.querySelector("img")).toHaveStyle({ objectFit: "cover" });
  });

  it("replaces a failed image with an accessible labeled placeholder", () => {
    window.localStorage.setItem("qel-language", "zh-TW");
    const { container } = renderAt(
      "/",
      <MediaSlot spec={imageSpec} label="研究圖像" caption="預覽圖說" />,
    );
    fireEvent.error(screen.getByRole("img", { name: "研究圖像替代文字" }));

    expect(
      screen.getByRole("img", { name: "研究圖像 · 圖片待補" }),
    ).toBeInTheDocument();
    expect(screen.getByText("預覽圖說")).toBeInTheDocument();
    expect(container.querySelector("figure > img")).not.toBeInTheDocument();
  });
});
