import { afterEach, describe, expect, it } from "vitest";
import { currentMembers, alumniMembers } from "./members";
import { peopleRecords } from "./placeholders/people";
import { principalInvestigator } from "./professor";
import { exampleContent } from "./exampleContent";
import { loadSiteContent, setSiteContent, siteContent } from "./siteContent";

/**
 * The real roster (names, portraits, programs) lives in the NAS website folder
 * and is never committed; these tests use the bundled fake example, which has
 * the same shapes.
 */
afterEach(() => {
  setSiteContent(exampleContent);
});
describe("roster from the NAS website folder", () => {
  it("keeps categories, one principal investigator and unique identities", () => {
    expect(currentMembers.every((p) => p.group !== "alumni")).toBe(true);
    expect(alumniMembers.every((p) => p.group === "alumni")).toBe(true);
    expect(new Set(peopleRecords.map((p) => p.id)).size).toBe(
      peopleRecords.length,
    );
    expect(
      peopleRecords.filter((p) => p.group === "principal-investigator"),
    ).toEqual([principalInvestigator]);
  });
  it("preserves supplied images, pending links and historical programs without inventing degrees", () => {
    const members = [...currentMembers, ...alumniMembers];
    expect(
      currentMembers[0]?.content["zh-TW"].other?.map((item) => [
        item.platform,
        item.href,
      ]),
    ).toEqual([
      ["github", undefined],
      ["game", undefined],
    ]);
    for (const person of members) {
      const profile = person.content["zh-TW"];
      expect(profile.graduatedYear).toBeUndefined();
      expect(profile.degree).toBeUndefined();
      expect(profile.contact).toBeUndefined();
    }
    const withProgram = alumniMembers.find(
      (p) => p.content["zh-TW"].otherDetails?.length,
    );
    expect(withProgram?.content["zh-TW"].otherDetails?.[0]?.["zh-TW"]).toMatch(
      /^舊頁紀錄：/,
    );
  });
});
describe("loading site content", () => {
  it("uses a well-formed bundle and keeps the defaults for anything malformed", () => {
    const real = setSiteContent({
      format: "qel-site-content",
      version: 1,
      pi: {
        zh: "某教授",
        en: "Dr. Someone",
        enName: "Someone",
        email: "a@b.c",
      },
      currentMembers: [],
      alumniMembers: "not a list",
      links: { platformHttps: "https://example.invalid/portal" },
    });
    expect(real.example).toBe(false);
    expect(real.pi.zh).toBe("某教授");
    expect(real.currentMembers).toEqual([]);
    expect(real.alumniMembers).toBe(exampleContent.alumniMembers);
    expect(real.links.platformHttps).toBe("https://example.invalid/portal");
    expect(
      setSiteContent({ format: "something else", pi: { zh: "x" } }).pi,
    ).toBe(exampleContent.pi);
  });
  it("accepts the gateway library and ignores a malformed one", () => {
    const lib = {
      format: "qel-approved-thesis-bibliography",
      version: 1,
      records: [{ id: "a" }],
      posters: [{ id: "p" }],
      files: {
        a: {
          bytes: 1,
          name: "a.pdf",
          url: "/api/web/library/0123456789abcdef",
        },
      },
    };
    expect(setSiteContent(null, lib).library.records).toHaveLength(1);
    expect(setSiteContent(null, { format: "x" }).library).toBe(
      exampleContent.library,
    );
  });
  it("loads content.json and the library, falling back when the NAS is unreachable", async () => {
    const calls: string[] = [];
    const ok = (body: unknown) =>
      Promise.resolve(new Response(JSON.stringify(body), { status: 200 }));
    await loadSiteContent(((url: string) => {
      calls.push(url);
      return url.endsWith("content.json")
        ? ok({
            ...exampleContent,
            example: undefined,
            pi: { ...exampleContent.pi, zh: "載入的教授" },
          })
        : ok(exampleContent.library);
    }) as typeof fetch);
    expect(calls).toEqual([
      "/site-content/content.json",
      "/api/web/library",
      "/api/web/people",
    ]);
    expect(siteContent().pi.zh).toBe("載入的教授");
    const warn = console.warn;
    console.warn = () => {};
    try {
      await loadSiteContent((() =>
        Promise.reject(new Error("offline"))) as typeof fetch);
    } finally {
      console.warn = warn;
    }
    expect(siteContent().pi).toBe(exampleContent.pi);
  });
});
