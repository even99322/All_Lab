import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { renderAt } from "../../test/render";
import { MemberFlipCard } from "./MemberFlipCard";
import { PeopleFlipCard } from "./PeopleFlipCard";
import { memberLinkPlatform } from "./memberLinks";
import type { PersonProfile, PersonRecord } from "../../content/schema/people";
import { currentMembers } from "../../content/members";

const text = (value: string) => ({ "zh-TW": value, en: value });
function member(
  extra: Partial<PersonProfile> = {},
  group: PersonRecord["group"] = "postdoc",
): PersonRecord {
  const profile = { name: text("測試姓名"), role: text("測試身分"), ...extra };
  return {
    id: "test-only-member",
    group,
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

describe("MemberFlipCard", () => {
  it("shows the supplied undergraduate identity with pending GitHub/game icons in Other, without invented URLs", async () => {
    const user = userEvent.setup();
    renderAt(
      "/people",
      <MemberFlipCard
        category="大學生"
        position={1}
        record={currentMembers[0]}
      />,
    );
    expect(document.querySelector(".member-card__front")!.textContent).toBe(
      "範例甲",
    );
    expect(screen.getByRole("img", { name: "範例甲" })).toHaveAttribute(
      "src",
      "/people/example-member.png",
    );
    await user.click(screen.getByRole("button", { name: "查看範例甲的簡介" }));
    expect(screen.getByText("Example Member")).toBeVisible();
    expect(screen.getByText("大學生")).toBeVisible();
    const other = screen.getByRole("region", { name: "Other" });
    expect(within(other).queryByRole("link")).toBeNull();
    expect(screen.queryByRole("heading", { name: "研究方向" })).toBeNull();
    for (const name of ["GitHub（連結待提供）", "遊戲（連結待提供）"])
      await user.click(within(other).getByRole("img", { name }));
    expect(document.querySelector(".member-flip-card")).toHaveAttribute(
      "data-flipped",
      "true",
    );
    expect(screen.queryByText(/Personal Links|電子郵件/)).toBeNull();
  });

  it("activates only supplied Other URLs and hides malformed destinations", async () => {
    const user = userEvent.setup();
    renderAt(
      "/people",
      <MemberFlipCard
        category="測試分類"
        position={1}
        record={member({
          other: [
            {
              label: text("Test game"),
              platform: "game",
              href: "https://example.org/test-game",
            },
            {
              label: text("Invalid other"),
              platform: "custom",
              href: "javascript:alert(1)",
            },
          ],
        })}
      />,
    );
    await user.click(screen.getByRole("button", { name: /查看測試姓名/ }));
    const other = screen.getByRole("region", { name: "Other" });
    const link = within(other).getByRole("link", { name: "Test game" });
    expect(link).toHaveAttribute("target", "_blank");
    await user.click(link);
    expect(document.querySelector(".member-flip-card")).toHaveAttribute(
      "data-flipped",
      "true",
    );
    expect(within(other).queryByText("Invalid other")).toBeNull();
  });
  it("has only portrait and name on the front; absent optional fields leave no sections or invented information", async () => {
    const user = userEvent.setup();
    renderAt("/people", <MemberFlipCard category="大學生" position={1} />);
    const front = document.querySelector(".member-card__front")!;
    expect(front.textContent).toBe("姓名待補");
    expect(front.querySelector("svg")).toBeNull();
    expect(front.querySelector("img")).toHaveAttribute(
      "data-portrait-placeholder",
    );
    const open = screen.getByRole("button", {
      name: "查看大學生第 1 張卡片的簡介",
    });
    open.focus();
    await user.keyboard("{Enter}");
    const back = screen.getByRole("button", {
      name: "返回大學生第 1 張卡片的卡片正面",
    });
    expect(back).toHaveFocus();
    const region = screen.getByRole("region", { name: "姓名待補" });
    expect(
      within(region).getByRole("heading", { name: "姓名待補" }),
    ).toBeVisible();
    expect(region.textContent).toContain("QEL / MEMBER");
    expect(document.querySelector(".member-card__footer")).toHaveTextContent(
      "QUANTUM ENGINEERING LAB",
    );
    expect(document.querySelector(".member-card__other")).toBeNull();
    expect(document.querySelector(".member-card__role")).toBeNull();
    expect(document.querySelector(".member-card__links")).toBeNull();
    expect(document.querySelector(".member-card__interests")).toBeNull();
    expect(front).toHaveAttribute("inert");
    await user.keyboard("{Escape}");
    expect(open).toHaveFocus();
    await user.keyboard(" ");
    await user.click(screen.getByRole("region", { name: "姓名待補" }));
    expect(open).toHaveFocus();
    expect(open).toHaveAttribute("aria-expanded", "false");
    expect(PeopleFlipCard).toBe(MemberFlipCard);
  });

  it("shows provided identity, degree and research only on the back; external icon links never flip it", async () => {
    const user = userEvent.setup();
    renderAt(
      "/people",
      <MemberFlipCard
        category="特聘博士"
        position={1}
        record={member({
          degree: text("測試學位"),
          biography: text("僅用於測試的簡介。"),
          researchInterests: [text("測試研究方向")],
          contact: {
            email: "never-shown@example.org",
            office: text("Office"),
            laboratory: text("Lab"),
            officePhone: "0",
            labPhone: "0",
          },
          links: [
            { label: text("GitHub"), href: "https://github.com/example" },
            { label: text("Invalid"), href: "javascript:alert(1)" },
            { label: text("Email"), href: "mailto:never-shown@example.org" },
          ],
        })}
      />,
    );
    expect(document.querySelector(".member-card__front")!.textContent).toBe(
      "測試姓名",
    );
    expect(screen.queryByRole("link", { name: "GitHub" })).toBeNull();
    await user.click(
      screen.getByRole("button", { name: "查看測試姓名的簡介" }),
    );
    expect(screen.getByText("測試身分")).toBeVisible();
    expect(screen.getByText("測試學位")).toBeVisible();
    expect(screen.getByText("測試研究方向")).toBeVisible();
    const link = screen.getByRole("link", { name: "GitHub" });
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(link.textContent).toBe("");
    expect(link.querySelector("svg")).not.toBeNull();
    await user.click(link);
    expect(document.querySelector(".member-flip-card")).toHaveAttribute(
      "data-flipped",
      "true",
    );
    expect(screen.queryByText("never-shown@example.org")).toBeNull();
    expect(screen.queryByRole("link", { name: /Invalid|Email/ })).toBeNull();
    await user.click(screen.getByRole("button", { name: /返回測試姓名/ }));
    expect(screen.getByRole("button", { name: /查看測試姓名/ })).toHaveFocus();
  });

  it("shows graduation only for alumni and keeps individual cards independent", async () => {
    const user = userEvent.setup();
    renderAt(
      "/people",
      <>
        <MemberFlipCard
          category="校友"
          position={1}
          record={member({ graduatedYear: 2024 }, "alumni")}
        />
        <MemberFlipCard
          category="特聘博士"
          position={2}
          record={member({ graduatedYear: 2025 })}
        />
      </>,
    );
    const cards = document.querySelectorAll(".member-flip-card");
    await user.click(within(cards[0] as HTMLElement).getByRole("button"));
    expect(screen.getByText("畢業於 2024 年")).toBeVisible();
    expect(cards[1]).toHaveAttribute("data-flipped", "false");
    await user.click(within(cards[1] as HTMLElement).getByRole("button"));
    expect(screen.queryByText("畢業於 2025 年")).toBeNull();
  });

  it.each(["dark", "light"])(
    "preserves the original photograph in %s without an image filter",
    (theme) => {
      window.localStorage.setItem("qel-theme-mode", theme);
      renderAt(
        "/people",
        <MemberFlipCard
          category="大學生"
          position={1}
          image={{ src: "/people/code-generator-3.png", alt: text("原始圖片") }}
        />,
      );
      expect(screen.getByRole("img", { name: "原始圖片" })).toHaveAttribute(
        "src",
        "/people/code-generator-3.png",
      );
      expect(screen.getByRole("img")).not.toHaveAttribute(
        "style",
        expect.stringContaining("filter"),
      );
    },
  );

  it("can use separately supplied appearance assets without converting photographs", () => {
    window.localStorage.setItem("qel-theme-mode", "light");
    renderAt(
      "/people",
      <MemberFlipCard
        category="測試分類"
        position={1}
        record={member({
          portrait: { src: "original.png", alt: text("原始圖片") },
          portraitVariants: {
            light: { src: "supplied-light.png", alt: text("提供的淺色素材") },
          },
        })}
      />,
    );
    expect(screen.getByRole("img")).toHaveAttribute(
      "src",
      "supplied-light.png",
    );
  });

  it("recognizes supported platforms and preserves explicit custom links", () => {
    for (const [url, platform] of [
      ["https://github.com/test", "github"],
      ["https://www.linkedin.com/in/test", "linkedin"],
      ["https://scholar.google.com/citations?user=test", "google-scholar"],
      ["https://orcid.org/0000", "orcid"],
      ["https://example.org", "website"],
    ] as const)
      expect(memberLinkPlatform(url)).toBe(platform);
    expect(memberLinkPlatform("https://example.org", "custom")).toBe("custom");
  });
});
