import { describe, expect, it } from "vitest";
import {
  JOURNAL_LIMITS,
  JournalError,
  addEntry,
  articleDraft,
  canReopen,
  canRestore,
  closeProject,
  emptyJournal,
  purgeExpired,
  reopenProject,
  restoreEntries,
  setRawLocation,
  type ClosingSummary,
  type JournalImage,
} from "./journal";

const T0 = "2026-12-12T00:00:00.000Z";
const at = (days: number) =>
  new Date(Date.parse(T0) + days * 864e5).toISOString();
const summary: ClosingSummary = {
  problems: "Lock-in drift",
  conclusions: "Use a slower sweep",
  findings: "Two modes hybridise",
  conditions: "5.01 GHz, 30 mm",
  outcomes: "Figure for the group meeting",
};
const img = (i: number): JournalImage => ({
  id: `i${i}`,
  name: `${i}.jpg`,
  dataUrl: "data:,",
  bytes: 10,
});
const code = (fn: () => unknown) => {
  try {
    fn();
  } catch (e) {
    return (e as JournalError).code;
  }
  return "ok";
};

describe("P01 work journal rules", () => {
  it("keeps only the three entry kinds, as plain text, and needs content", () => {
    let j = emptyJournal("p1");
    j = addEntry(
      j,
      { kind: "problem", text: "  Noise at 5 GHz  " },
      "member",
      T0,
      "e1",
    );
    expect(j.entries[0]).toMatchObject({
      kind: "problem",
      text: "Noise at 5 GHz",
    });
    expect(
      code(() =>
        addEntry(j, { kind: "finding", text: "   " }, "member", T0, "e2"),
      ),
    ).toBe("empty");
    expect(
      code(() =>
        addEntry(j, { kind: "finding", text: "x" }, "alumni", T0, "e2"),
      ),
    ).toBe("forbidden");
  });

  it("caps a project journal at 50 images", () => {
    let j = emptyJournal("p1");
    j = addEntry(
      j,
      {
        kind: "finding",
        text: "a",
        images: Array.from({ length: 49 }, (_, i) => img(i)),
      },
      "owner",
      T0,
      "e1",
    );
    expect(JOURNAL_LIMITS.images).toBe(50);
    expect(
      code(() =>
        addEntry(
          j,
          { kind: "finding", text: "b", images: [img(98), img(99)] },
          "owner",
          T0,
          "e2",
        ),
      ),
    ).toBe("images");
    expect(
      addEntry(
        j,
        { kind: "finding", text: "c", images: [img(97)] },
        "owner",
        T0,
        "e3",
      ).entries,
    ).toHaveLength(2);
  });

  it("keeps the raw data location as the exact text given", () => {
    const text = "\\\\nas\\qel\\2026\\yig run 3\\*.csv";
    expect(setRawLocation(emptyJournal("p"), text, "owner").rawLocation).toBe(
      text,
    );
  });

  it("closing needs conclusions and the knowledge-base step, then clears the journal", () => {
    let j = addEntry(
      emptyJournal("p1"),
      { kind: "problem", text: "x" },
      "owner",
      T0,
      "e1",
    );
    expect(
      code(() =>
        closeProject(j, { ...summary, conclusions: " " }, true, "owner", T0),
      ),
    ).toBe("summary");
    expect(code(() => closeProject(j, summary, false, "owner", T0))).toBe(
      "article",
    );
    expect(code(() => closeProject(j, summary, true, "member", T0))).toBe(
      "forbidden",
    );
    j = closeProject(j, summary, true, "owner", T0);
    expect(j.state).toBe("closed");
    expect(j.entries).toHaveLength(0);
    expect(j.cleared).toHaveLength(1);
    expect(j.summary?.conclusions).toBe("Use a slower sweep");
  });

  it("owner and staff can reopen within one month; entries come back", () => {
    const j = closeProject(
      addEntry(
        emptyJournal("p1"),
        { kind: "problem", text: "x" },
        "owner",
        T0,
        "e1",
      ),
      summary,
      true,
      "owner",
      T0,
    );
    expect(canReopen(j, "owner", at(20))).toBe(true);
    expect(canReopen(j, "staff", at(20))).toBe(true);
    expect(canReopen(j, "member", at(20))).toBe(false);
    expect(canReopen(j, "owner", at(40))).toBe(false);
    const back = reopenProject(j, "staff", at(20));
    expect(back.state).toBe("open");
    expect(back.entries.map((e) => e.id)).toEqual(["e1"]);
    expect(code(() => reopenProject(j, "owner", at(40)))).toBe("window");
  });

  it("staff can restore the cleared journal for three months, then it is deleted for good", () => {
    const j = closeProject(
      addEntry(
        emptyJournal("p1"),
        { kind: "problem", text: "x" },
        "owner",
        T0,
        "e1",
      ),
      summary,
      true,
      "owner",
      T0,
    );
    expect(canRestore(j, "owner", at(30))).toBe(false);
    expect(canRestore(j, "staff", at(80))).toBe(true);
    expect(restoreEntries(j, "staff", at(80)).restored).toBe(true);
    expect(purgeExpired(j, at(80)).cleared).toHaveLength(1);
    const gone = purgeExpired(j, at(100));
    expect(gone.cleared).toBeUndefined();
    expect(gone.summary?.conclusions).toBe("Use a slower sweep");
    expect(canRestore(gone, "staff", at(100))).toBe(false);
  });

  it("builds a knowledge-base draft from the summary and raw location", () => {
    const d = articleDraft("YIG run", summary, "NAS/yig/run3");
    expect(d).toContain("# YIG run");
    expect(d).toContain("## 討論後的結論\nUse a slower sweep");
    expect(d).toContain("## 原始數據位置\nNAS/yig/run3");
  });
});
