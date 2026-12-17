import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { renderAt } from "../../test/render";
import type { PersonProfile, PersonRecord } from "../../content/schema/people";
import { alumniMembers } from "../../content/members";
import { AlumniBadge } from "./AlumniBadge";
const text = (value: string) => ({ "zh-TW": value, en: value });
function record(extra: Partial<PersonProfile> = {}): PersonRecord {
  const profile = { name: text("測試校友"), role: text("校友"), ...extra };
  return {
    id: "test-only-alumni-badge",
    group: "alumni",
    state: "verified",
    visible: true,
    displayOrder: 0,
    content: { "zh-TW": profile, en: profile },
  };
}
afterEach(() => {
  cleanup();
  window.localStorage.clear();
});
describe("AlumniBadge", () => {
  it("fills every supplied Chinese name on the upper arc and leaves unknown romanizations and cohorts absent", () => {
    renderAt(
      "/people",
      <>
        {alumniMembers.map((member) => (
          <AlumniBadge key={member.id} record={member} />
        ))}
      </>,
    );
    expect(document.querySelectorAll(".alumni-badge")).toHaveLength(
      alumniMembers.length,
    );
    expect(
      [...document.querySelectorAll(".alumni-badge__chinese-name")].map(
        (el) => el.textContent,
      ),
    ).toEqual(
      alumniMembers.map((member) => member.content["zh-TW"].name["zh-TW"]),
    );
    expect(document.querySelector(".alumni-badge__roman-name")).toBeNull();
    expect(document.querySelector(".alumni-badge__cohort")).toBeNull();
    expect(
      document.querySelectorAll(".alumni-badge__placeholder"),
    ).toHaveLength(
      alumniMembers.filter((m) => !m.content["zh-TW"].portrait).length,
    );
    expect(
      new Set(
        [...document.querySelectorAll(".alumni-badge__names path")].map(
          (el) => el.id,
        ),
      ).size,
    ).toBe(alumniMembers.length * 2);
  });
  it("uses the explicitly associated portraits, with a supplied GIF and its reduced-motion poster", () => {
    const animated = alumniMembers.find((record) =>
      record.content["zh-TW"].portrait?.src.endsWith(".gif"),
    )!;
    const name = animated.content["zh-TW"].name["zh-TW"];
    renderAt("/people", <AlumniBadge record={animated} />);
    expect(screen.getByRole("img", { name })).toHaveAttribute(
      "src",
      animated.content["zh-TW"].portrait!.src,
    );
    expect(document.querySelector("picture source")).toHaveAttribute(
      "media",
      "(prefers-reduced-motion: reduce)",
    );
    expect(document.querySelector("picture source")).toHaveAttribute(
      "srcset",
      animated.content["zh-TW"].portrait!.stillSrc!,
    );
    expect(document.querySelector(".alumni-badge__roman-name")).toBeNull();
  });
  it("uses original pictures with an adjustable circular crop and only an explicitly supplied lower-arc romanization", () => {
    renderAt(
      "/people",
      <AlumniBadge
        record={record({
          romanizedName: "Supplied Romanization",
          portrait: { src: "original-photo.png", alt: text("原始照片") },
          portraitPosition: { x: 40, y: 60 },
        })}
      />,
    );
    expect(screen.getByRole("img", { name: "原始照片" })).toHaveAttribute(
      "src",
      "original-photo.png",
    );
    expect(screen.getByRole("img")).toHaveStyle({ objectPosition: "40% 60%" });
    expect(
      document.querySelector(".alumni-badge__roman-name")!.textContent,
    ).toBe("Supplied Romanization");
    expect(
      document.querySelector(".alumni-badge__roman-name textPath"),
    ).toHaveAttribute("href", expect.stringContaining("-roman"));
  });
  it("flips by Enter/Space and returns on Escape with active-face focus; prohibited/unknown fields are not rendered", async () => {
    const user = userEvent.setup();
    renderAt(
      "/people",
      <AlumniBadge
        record={record({
          degree: text("Do not show degree"),
          graduatedYear: 2024,
          contact: {
            email: "hidden@example.org",
            office: text("Office"),
            laboratory: text("Lab"),
            officePhone: "0",
            labPhone: "0",
          },
        })}
      />,
    );
    const front = screen.getByRole("button", {
      name: "查看測試校友的校友資料",
    });
    front.focus();
    await user.keyboard("{Enter}");
    const back = screen.getByRole("button", { name: "返回測試校友的肖像" });
    expect(back).toHaveFocus();
    expect(document.querySelector(".alumni-badge__front")).toHaveAttribute(
      "inert",
    );
    expect(
      screen.queryByText(/2024|Do not show degree|hidden@example.org/),
    ).toBeNull();
    expect(screen.queryByText("Research")).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
    await user.keyboard("{Escape}");
    expect(front).toHaveFocus();
    await user.keyboard(" ");
    await user.click(screen.getByRole("heading", { name: "測試校友" }));
    expect(front).toHaveFocus();
  });
  it("opens long research/all links in the existing accessible dialog and keeps link clicks independent of flipping", async () => {
    const user = userEvent.setup();
    renderAt(
      "/people",
      <AlumniBadge
        record={record({
          alumniCohort: 3,
          researchInterests: [text("Long supplied research ".repeat(30))],
          links: [1, 2, 3].map((i) => ({
            label: text("Link " + i),
            href: "https://example.org/test-" + i,
          })),
        })}
      />,
    );
    await user.click(
      screen.getByRole("button", { name: "查看測試校友的校友資料" }),
    );
    expect(screen.getByText("第 3 屆校友")).toBeVisible();
    await user.click(screen.getByRole("link", { name: "Link 1" }));
    expect(document.querySelector(".alumni-badge")).toHaveAttribute(
      "data-flipped",
      "true",
    );
    await user.click(
      screen.getByRole("button", { name: "查看測試校友的完整研究方向" }),
    );
    const dialog = screen.getByRole("dialog", { name: "測試校友・校友資料" });
    expect(
      within(dialog).getByRole("link", { name: "Link 3" }),
    ).toHaveAttribute("target", "_blank");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.querySelector(".alumni-badge")).toHaveAttribute(
      "data-flipped",
      "true",
    );
  });
  it.each(["dark", "light"])(
    "keeps the same original source in %s",
    (theme) => {
      window.localStorage.setItem("qel-theme-mode", theme);
      renderAt(
        "/people",
        <AlumniBadge
          record={record({
            portrait: { src: "original-photo.png", alt: text("原始照片") },
          })}
        />,
      );
      expect(screen.getByRole("img")).toHaveAttribute(
        "src",
        "original-photo.png",
      );
    },
  );
});
