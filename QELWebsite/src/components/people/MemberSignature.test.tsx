import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { renderAt } from "../../test/render";
import { MemberFlipCard } from "./MemberFlipCard";
import { currentMembers } from "../../content/members";
import type { PersonRecord } from "../../content/schema/people";

afterEach(() => {
  cleanup();
  window.localStorage.clear();
});
const supplied = currentMembers[0]!;
describe("supplied bilingual signature on holographic cards", () => {
  it.each([
    ["zh-TW", "範例甲", "Example Member", "en"],
    ["en", "Example Member", "範例甲", "zh-TW"],
  ])(
    "keeps %s primary and shows the supplied other-language handwritten signature",
    (locale, primary, secondary, secondaryLocale) => {
      localStorage.setItem("qel-language", locale);
      renderAt(
        "/people",
        <MemberFlipCard
          holographic
          category="Member"
          position={1}
          record={supplied}
        />,
      );
      const panel = document.querySelector(".member-card__identity")!;
      expect(panel.querySelector("h3")).toHaveTextContent(primary!);
      const signature = panel.querySelector(".member-card__signature");
      expect(signature).toHaveTextContent(secondary!);
      expect(signature).toHaveAttribute("lang", secondaryLocale);
      expect(signature).toHaveAttribute("aria-hidden", "true");
      expect(panel).toHaveAttribute("data-has-signature", "true");
    },
  );
  it("keeps non-holographic settings previews exactly single-name on the front", () => {
    renderAt(
      "/workspace/settings",
      <MemberFlipCard category="Member" position={1} record={supplied} />,
    );
    expect(document.querySelector(".member-card__front")!.textContent).toBe(
      "範例甲",
    );
    expect(document.querySelector(".member-card__signature")).toBeNull();
  });
  it.each(["zh-TW", "en"])(
    "never invents an English spelling for the other members in %s",
    (locale) => {
      localStorage.setItem("qel-language", locale);
      renderAt(
        "/people",
        <>
          {currentMembers.slice(1).map((record) => (
            <MemberFlipCard
              key={record.id}
              holographic
              category="Member"
              position={1}
              record={record}
            />
          ))}
        </>,
      );
      expect(document.querySelectorAll(".member-flip-card")).toHaveLength(
        currentMembers.length - 1,
      );
      expect(document.querySelectorAll(".member-card__signature")).toHaveLength(
        0,
      );
    },
  );
  it("can use opposite-locale supplied names when no secondaryName field is present", () => {
    const profile = { ...supplied.content.en, secondaryName: undefined };
    const record: PersonRecord = {
      ...supplied,
      content: { en: profile, "zh-TW": profile },
    };
    renderAt(
      "/people",
      <MemberFlipCard
        holographic
        category="Member"
        position={1}
        record={record}
      />,
    );
    expect(document.querySelector(".member-card__signature")).toHaveTextContent(
      "Example Member",
    );
  });
  it("keeps flip and Escape keyboard behavior and the full bilingual biography", async () => {
    const user = userEvent.setup();
    renderAt(
      "/people",
      <MemberFlipCard
        holographic
        category="Member"
        position={1}
        record={supplied}
      />,
    );
    const open = screen.getByRole("button", { name: "查看範例甲的簡介" });
    open.focus();
    await user.keyboard("{Enter}");
    expect(document.querySelector(".member-flip-card")).toHaveAttribute(
      "data-flipped",
      "true",
    );
    expect(
      screen.getByText("Example Member", {
        selector: ".member-card__secondary-name",
      }),
    ).toBeVisible();
    await user.keyboard("{Escape}");
    expect(open).toHaveFocus();
    expect(document.querySelector(".member-card__signature")).toHaveTextContent(
      "Example Member",
    );
  });
});
