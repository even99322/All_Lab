import { cleanup, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { renderAt } from "../test/render";
import { routePaths } from "./routeDefinitions";

function metaContent(selector: string) {
  return document.querySelector<HTMLMetaElement>(selector)?.content ?? "";
}

afterEach(() => {
  cleanup();
  window.localStorage.clear();
});

describe("public route metadata", () => {
  it.each([
    ["zh-TW", "zh_TW"],
    ["en", "en_US"],
  ] as const)(
    "keeps titles and social metadata aligned for %s",
    async (locale, ogLocale) => {
      window.localStorage.setItem("qel-language", locale);
      renderAt(routePaths.contact);
      await screen.findByRole("heading", { level: 1 });

      await waitFor(() => {
        const pageTitle = document.title.replace(/ \| QEL$/, "");
        expect(document.documentElement.lang).toBe(locale);
        expect(document.title).toMatch(/ \| QEL$/);
        expect(metaContent('meta[name="description"]')).not.toBe("");
        expect(metaContent('meta[property="og:title"]')).toBe(pageTitle);
        expect(metaContent('meta[property="og:description"]')).toBe(
          metaContent('meta[name="description"]'),
        );
        expect(metaContent('meta[property="og:site_name"]')).toBe(
          "QEL | Quantum Engineering Lab",
        );
        expect(metaContent('meta[property="og:type"]')).toBe("website");
        expect(metaContent('meta[property="og:locale"]')).toBe(ogLocale);
        expect(metaContent('meta[name="twitter:title"]')).toBe(pageTitle);
        expect(metaContent('meta[name="twitter:card"]')).toBe("summary");
        expect(metaContent('meta[name="robots"]')).toBe("noindex, nofollow");
        expect(document.querySelector('link[rel="canonical"]')).toBeNull();
      });
    },
  );

  it("keeps unavailable article routes localized and out of article metadata", async () => {
    renderAt("/news/unpublished-story");
    await screen.findByRole("heading", {
      level: 1,
      name: "目前無法顯示此文章",
    });
    await waitFor(() => {
      expect(document.title).toBe("目前無法顯示此文章 | QEL");
      expect(metaContent('meta[property="og:title"]')).toBe(
        "目前無法顯示此文章",
      );
      expect(metaContent('meta[property="og:type"]')).toBe("website");
    });
  });

  it("prevents the preview origin from being indexed", () => {
    const robots = readFileSync("public/robots.txt", "utf8");
    expect(robots).toContain("User-agent: *");
    expect(robots).toContain("Disallow: /");
  });
});
