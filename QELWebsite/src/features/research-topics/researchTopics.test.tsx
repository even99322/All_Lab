import { afterEach, expect, it } from "vitest";
import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderAt } from "../../test/render";
import { ResearchPage } from "../../pages/public/ResearchPage";
import { researchTopics } from "./content";
afterEach(() => {
  cleanup();
  localStorage.clear();
});
it.each(["zh-TW", "en"] as const)(
  "renders all six bilingual concepts without the private experience: %s",
  (locale) => {
    localStorage.setItem("qel-language", locale);
    renderAt("/research", <ResearchPage />);
    for (const topic of researchTopics) {
      expect(
        screen.getByRole("button", {
          name:
            locale === "en"
              ? `About ${topic.en.name}`
              : `認識${topic[locale].name}`,
        }),
      ).toBeVisible();
      expect(topic.en.summary.length).toBeGreaterThan(70);
      expect(topic["zh-TW"].summary.length).toBeGreaterThan(40);
      expect(topic.reference.url).toMatch(/^https:\/\/doi.org\//);
    }
    expect(document.querySelector("canvas")).toBeNull();
    expect(document.querySelector("#cpa-experience")).toBeNull();
    expect(screen.queryByRole("link", { name: /Interactive Lab/ })).toBeNull();
  },
);
it("concept dialog supports keyboard entry, Escape, focus return and primary reference", async () => {
  const user = userEvent.setup();
  localStorage.setItem("qel-language", "en");
  renderAt("/research", <ResearchPage />);
  const trigger = screen.getByRole("button", {
    name: "About Coherent Perfect Absorption",
  });
  trigger.focus();
  await user.keyboard("{Enter}");
  const dialog = screen.getByRole("dialog");
  expect(
    within(dialog).getByRole("heading", { name: "What is it?" }),
  ).toBeVisible();
  expect(within(dialog).getByRole("link")).toHaveAttribute(
    "href",
    researchTopics.find((t) => t.id === "cpa")!.reference.url,
  );
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(trigger).toHaveFocus();
});

it.each(["en", "zh-TW"] as const)(
  "keeps the ordered editorial index and every complete concept note text-only: %s",
  async (locale) => {
    const user = userEvent.setup();
    localStorage.setItem("qel-language", locale);
    renderAt("/research", <ResearchPage />);
    const list = screen.getByRole("list", {
      name: locale === "en" ? "Six research topics" : "六個研究主題",
    });
    expect(
      within(list)
        .getAllByRole("heading", { level: 3 })
        .map((x) => x.textContent),
    ).toEqual([
      "Hermitian Systems",
      "Non-Hermitian Physics",
      "Exceptional Points",
      "Coherent Perfect Absorption",
      "Cavity Magnonics",
      "Giant Coupling Systems",
    ]);
    expect(within(list).getAllByRole("listitem")).toHaveLength(6);
    // the only drawing is the decorative (aria-hidden) orbit in the hero
    expect(
      [
        ...document.querySelectorAll(
          "main svg, main img, main canvas, main figure, main [role=img]",
        ),
      ].filter((el) => !el.closest(".research-orbit")),
    ).toHaveLength(0);
    expect(document.querySelector(".research-orbit__svg")).toHaveAttribute(
      "aria-hidden",
      "true",
    );
    for (const topic of researchTopics) {
      const trigger = screen.getByRole("button", {
        name:
          locale === "en"
            ? `About ${topic.en.name}`
            : `認識${topic[locale].name}`,
      });
      await user.click(trigger);
      const dialog = screen.getByRole("dialog");
      for (const value of [
        topic[locale].summary,
        topic[locale].what,
        topic[locale].why,
        topic[locale].idea,
        topic[locale].caution,
        topic.formula,
      ]) {
        expect(within(dialog).getByText(value)).toBeVisible();
      }
      expect(within(dialog).getByRole("link")).toHaveAttribute(
        "href",
        topic.reference.url,
      );
      expect(
        dialog.querySelector("svg,img,canvas,figure,[role=img]"),
      ).toBeNull();
      await user.keyboard("{Escape}");
      expect(trigger).toHaveFocus();
    }
  },
);

it("topic chips and the orbit share one highlight, a fixed card and the concept notes", async () => {
  const user = userEvent.setup();
  localStorage.setItem("qel-language", "en");
  renderAt("/research", <ResearchPage />);
  const chips = screen.getByRole("group", { name: "Research topics" });
  const chip = within(chips).getByRole("button", {
    name: "Exceptional Points",
  });
  await user.hover(chip);
  expect(chip).toHaveAttribute("aria-pressed", "true");
  expect(document.querySelector(".research-orbit__card")).toHaveClass(
    "is-open",
  );
  expect(
    screen.getByRole("heading", { level: 2, name: /Exceptional Points/ }),
  ).toBeVisible();
  expect(
    document.querySelector(".research-index__item.is-active h3"),
  ).toHaveTextContent("Exceptional Points");
  expect(
    document.querySelector(".research-orbit__node.is-active"),
  ).not.toBeNull();
  await user.click(chip);
  expect(screen.getByRole("dialog")).toBeVisible();
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).toBeNull();
  await user.click(
    within(
      document.querySelector(".research-orbit__card") as HTMLElement,
    ).getByRole("button", { name: "Open concept notes: Exceptional Points" }),
  );
  expect(screen.getByRole("dialog")).toBeVisible();
});
