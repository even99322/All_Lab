import { describe, expect, it } from "vitest";
import type { PublicationRecord } from "../../content/schema/publication";
import { getSafeHttpsUrl } from "../../content/externalLinks";
import {
  DEFAULT_PUBLICATION_FILTERS,
  filterPublicationRecords,
  getPublicationUrl,
  groupPublicationsByYear,
} from "./publicationFilters";

const fixtureRecords: PublicationRecord[] = [
  {
    id: "fixture-new",
    state: "published",
    displayOrder: 1,
    visible: true,
    content: {
      "zh-TW": {
        title: {
          "zh-TW": "量子波導中的光子",
          en: "Photons in a quantum waveguide",
        },
        authors: ["A. Example", "B. Researcher"],
        venue: "Journal of Example Studies",
        year: 2024,
        doi: "10.1234/example.2024",
        type: "journal",
      },
      en: {
        title: {
          "zh-TW": "量子波導中的光子",
          en: "Photons in a quantum waveguide",
        },
        authors: ["A. Example", "B. Researcher"],
        venue: "Journal of Example Studies",
        year: 2024,
        doi: "10.1234/example.2024",
        type: "journal",
      },
    },
  },
  {
    id: "fixture-old",
    state: "verified",
    displayOrder: 2,
    visible: true,
    content: {
      "zh-TW": {
        title: {
          "zh-TW": "磁性系統研究方法",
          en: "Methods for magnetic systems",
        },
        authors: ["C. Scholar"],
        venue: "International Example Conference",
        year: 2021,
        type: "conference",
      },
      en: {
        title: {
          "zh-TW": "磁性系統研究方法",
          en: "Methods for magnetic systems",
        },
        authors: ["C. Scholar"],
        venue: "International Example Conference",
        year: 2021,
        type: "conference",
      },
    },
  },
];

describe("publication filtering", () => {
  it("searches localized title, authors, venue, and DOI", () => {
    expect(
      filterPublicationRecords(
        fixtureRecords,
        { ...DEFAULT_PUBLICATION_FILTERS, query: "waveguide" },
        "en",
      ).map((record) => record.id),
    ).toEqual(["fixture-new"]);
    expect(
      filterPublicationRecords(
        fixtureRecords,
        { ...DEFAULT_PUBLICATION_FILTERS, query: "C. scholar" },
        "en",
      ).map((record) => record.id),
    ).toEqual(["fixture-old"]);
    expect(
      filterPublicationRecords(
        fixtureRecords,
        { ...DEFAULT_PUBLICATION_FILTERS, query: "量子波導" },
        "zh-TW",
      ).map((record) => record.id),
    ).toEqual(["fixture-new"]);
  });

  it("combines year and type filters and applies the selected sort", () => {
    expect(
      filterPublicationRecords(
        fixtureRecords,
        { ...DEFAULT_PUBLICATION_FILTERS, year: "2024", type: "journal" },
        "en",
      ).map((record) => record.id),
    ).toEqual(["fixture-new"]);
    expect(
      filterPublicationRecords(
        fixtureRecords,
        { ...DEFAULT_PUBLICATION_FILTERS, sort: "year-asc" },
        "en",
      ).map((record) => record.id),
    ).toEqual(["fixture-old", "fixture-new"]);
    expect(
      filterPublicationRecords(
        fixtureRecords,
        { ...DEFAULT_PUBLICATION_FILTERS, sort: "title" },
        "en",
      ).map((record) => record.id),
    ).toEqual(["fixture-old", "fixture-new"]);
  });

  it("ignores invalid filter values and falls back to newest-first", () => {
    expect(
      filterPublicationRecords(
        fixtureRecords,
        {
          ...DEFAULT_PUBLICATION_FILTERS,
          year: "not-a-year",
          type: "unknown",
          sort: "bad",
        },
        "en",
      ).map((record) => record.id),
    ).toEqual(["fixture-new", "fixture-old"]);
  });

  it("groups years newest first and puts unyearned records last", () => {
    const records: PublicationRecord[] = [
      ...fixtureRecords,
      {
        id: "fixture-no-year",
        state: "verified",
        displayOrder: 3,
        visible: true,
        content: {
          "zh-TW": {
            title: { "zh-TW": "未標示年份", en: "Year not listed" },
            authors: [],
            type: "other",
          },
          en: {
            title: { "zh-TW": "未標示年份", en: "Year not listed" },
            authors: [],
            type: "other",
          },
        },
      },
    ];
    expect(
      groupPublicationsByYear(records, "en").map((group) => group.year),
    ).toEqual([2024, 2021, undefined]);
  });

  it("allows HTTPS sources and DOI links while rejecting unsafe schemes", () => {
    expect(
      getPublicationUrl({
        title: { "zh-TW": "測試", en: "Test" },
        authors: [],
        doi: "10.1234/example.2024",
        type: "journal",
      }),
    ).toBe("https://doi.org/10.1234/example.2024");
    expect(
      getPublicationUrl({
        title: { "zh-TW": "測試", en: "Test" },
        authors: [],
        url: "javascript:alert(1)",
        doi: "not-a-doi",
        type: "other",
      }),
    ).toBeUndefined();
    expect(getSafeHttpsUrl("http://example.org")).toBeUndefined();
    expect(getSafeHttpsUrl("https://example.org/profile")).toBe(
      "https://example.org/profile",
    );
  });
});
