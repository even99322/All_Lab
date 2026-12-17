import { describe, expect, it } from "vitest";
import { exampleContent } from "../../content/exampleContent";
import {
  bibliographicText,
  filterLiterature,
  readApprovedTheses,
  readGlobalBibliography,
  posterEntries,
  safeDoi,
  thesisEntries,
} from "./model";
import { defaultLiteratureFilters, topicIds } from "./types";

type Article = {
  doi: string;
  title: string;
  year: number;
  authors: { name: string }[];
};
/** The real Crossref snapshot lives on the NAS; the bundled example has the same format. */
const snapshot = exampleContent.literature as unknown as {
  articles: Article[];
};
const approved = {
  id: "approved-thesis",
  title: "QA thesis",
  author: "QA author",
  degree: "master",
  date: "2025-06",
  consentedAt: "2026-10-16T01:00:00.000Z",
  publishedAt: "2026-10-16T02:00:00.000Z",
};
const registry = (records: unknown[]) => ({
  format: "qel-approved-thesis-bibliography",
  version: 1,
  records,
});
describe("bibliography source and consent boundary", () => {
  it("retains all source records, DOI identities, author order and the five research areas", () => {
    const records = readGlobalBibliography(snapshot);
    expect(records).toHaveLength(snapshot.articles.length);
    expect(new Set(records.map((r) => r.id)).size).toBe(records.length);
    for (const r of records)
      expect(r.topicIds.every((id) => topicIds.includes(id))).toBe(true);
    for (const raw of snapshot.articles) {
      const record = records.find((r) => r.doi === raw.doi)!;
      expect(record.authors).toEqual(raw.authors.map((a) => a.name));
      expect(record.title).toBe(bibliographicText(raw.title));
      expect(record.year).toBe(raw.year);
    }
    expect(JSON.stringify(snapshot)).not.toMatch(
      /"abstract"|"pdf"|"citationCount"/,
    );
  });
  it("rejects unsafe DOI schemes and renders source markup as inert plain text", () => {
    expect(safeDoi("javascript:alert(1)")).toBeNull();
    expect(safeDoi("https://example.com/file.pdf")).toBeNull();
    expect(bibliographicText("Quantum <mml:mi>ϕ</mml:mi> &amp; waves")).toBe(
      "Quantum ϕ & waves",
    );
  });
  it("uses only approved consented records and never leaks notes, file links or private fields", () => {
    const records = readApprovedTheses(
      registry([
        approved,
        { ...approved, id: "missing-consent", consentedAt: null },
        { ...approved, id: "private-note", notes: "private" },
        {
          ...approved,
          id: "file-leak",
          downloadUrl: "https://not-public.invalid/private.pdf",
        },
        { ...approved, id: "bad-date", date: "2025-02-31" },
        { ...approved, id: "draft", publishedAt: null },
        approved,
      ]),
    );
    expect(records).toEqual([approved]);
    const [entry] = thesisEntries(records);
    expect(entry).toMatchObject({
      source: "theses",
      degree: "master",
      url: null,
      doi: null,
    });
    expect(entry).not.toHaveProperty("notes");
    expect(entry).not.toHaveProperty("downloadUrl");
  });
  it("combines source, degree, year and AND text terms; sorts actual source years", () => {
    const records = [
      ...readGlobalBibliography(snapshot),
      ...thesisEntries(readApprovedTheses(registry([approved]))),
    ];
    const selected = filterLiterature(records, {
      ...defaultLiteratureFilters,
      source: "theses",
      degree: "master",
      year: "2025",
      query: "QA author",
    });
    expect(selected).toHaveLength(1);
    expect(
      filterLiterature(records, {
        ...defaultLiteratureFilters,
        source: "global",
        query: "not-a-real-title-92837",
      }),
    ).toEqual([]);
    const sorted = filterLiterature(records, defaultLiteratureFilters);
    expect(sorted.map((r) => r.year)).toEqual(
      sorted.map((r) => r.year).sort((a, b) => b - a),
    );
  });
});

describe("lab files from the NAS website folder", () => {
  it("links theses and posters to the gateway download only", () => {
    const files = {
      "approved-thesis": { url: "/api/web/library/0123456789abcdef" },
      p1: { url: "https://elsewhere.example/x.pdf" },
    };
    const [t] = thesisEntries(readApprovedTheses(registry([approved])), files);
    expect(t?.fileUrl).toBe("/api/web/library/0123456789abcdef");
    const posters = posterEntries(
      [
        { id: "p1", title: "Poster", author: "QA author", date: "2024" },
        { id: "bad id", title: "x", author: "y", date: "2024" },
        { id: "p2", title: "No date", author: "y", date: "someday" },
      ],
      files,
    );
    expect(posters).toHaveLength(1);
    expect(posters[0]).toMatchObject({
      source: "posters",
      year: 2024,
      fileUrl: null,
    });
  });
});
