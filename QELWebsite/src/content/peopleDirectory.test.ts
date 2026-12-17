import { describe, expect, it } from "vitest";
import { namedPeople, reconcilePeople } from "./peopleDirectory";
import { peopleRecords } from "./placeholders/people";
import { alumniMembers, currentMembers } from "./members";
import { emptyProfile } from "../features/profile-settings/profile";
import { projectMemberPublication } from "../features/profile-settings/memberPublication";

const context = {
  publicId: "public-member-01",
  group: "master-student" as const,
  displayOrder: 50,
  consent: true,
};
const draft = () => ({
  ...emptyProfile(),
  name: "新成員",
  englishName: "New Member",
});
const publication = () => projectMemberPublication(draft(), context)!;

describe("account-ready public directory boundary", () => {
  it("preserves every approved current and alumni identity", () => {
    const result = reconcilePeople(peopleRecords);
    expect(
      result.filter(
        (p) => p.group !== "alumni" && p.group !== "principal-investigator",
      ),
    ).toHaveLength(currentMembers.length);
    expect(result.filter((p) => p.group === "alumni")).toHaveLength(
      alumniMembers.length,
    );
    expect(result).toHaveLength(peopleRecords.length);
  });
  it("omits nameless records in the active language, not named members without a portrait", () => {
    const record = publication();
    const blank = {
      ...record,
      content: {
        ...record.content,
        en: { ...record.content.en, name: { en: "  ", "zh-TW": "新成員" } },
      },
    };
    expect(namedPeople([blank], "en")).toEqual([]);
    expect(namedPeople([blank], "zh-TW")).toHaveLength(1);
    expect(namedPeople([record], "en")).toEqual([record]);
    expect(record.content.en.portrait).toBeUndefined();
  });
  it("adds a new public identity and upserts edits without duplicate cards", () => {
    const first = reconcilePeople(peopleRecords, [
      { id: context.publicId, record: publication() },
    ]);
    const edit = projectMemberPublication(
      { ...draft(), name: "更正姓名", bio: "Updated" },
      context,
    )!;
    const second = reconcilePeople(first, [
      { id: context.publicId, record: edit },
    ]);
    expect(first).toHaveLength(peopleRecords.length + 1);
    expect(second).toHaveLength(peopleRecords.length + 1);
    expect(
      second.find((p) => p.id === context.publicId)?.content.en.name.en,
    ).toBe("更正姓名");
    expect(
      second.find((p) => p.id === context.publicId)?.content.en.biography?.en,
    ).toBe("Updated");
  });
  it("links an existing approved roster identity without matching names", () => {
    const existing = peopleRecords.find((p) => p.group === "undergraduate")!;
    const edit = projectMemberPublication(draft(), {
      ...context,
      publicId: existing.id,
    })!;
    expect(
      reconcilePeople(peopleRecords, [{ id: existing.id, record: edit }]),
    ).toHaveLength(peopleRecords.length);
    const sameName = projectMemberPublication(
      { ...draft(), name: existing.content.en.name.en },
      context,
    )!;
    expect(
      reconcilePeople(peopleRecords, [
        { id: context.publicId, record: sameName },
      ]),
    ).toHaveLength(peopleRecords.length + 1);
  });
  it("moves a stable identity to alumni without leaving a current-member duplicate", () => {
    const current = publication();
    const alumnus = projectMemberPublication(draft(), {
      ...context,
      group: "alumni",
    })!;
    const result = reconcilePeople(
      [current],
      [{ id: context.publicId, record: alumnus }],
    );
    expect(result).toHaveLength(1);
    expect(result[0]?.group).toBe("alumni");
  });
  it("projects only consented public fields and uses the staff category", () => {
    const data = {
      ...draft(),
      stage: "postdoc" as const,
      email: "private@example.com",
      github: "https://example.com/private",
      joinedYear: "2025",
      bio: "Visible bio",
    };
    const record = projectMemberPublication(data, context)!;
    expect(record.group).toBe("master-student");
    expect(JSON.stringify(record)).not.toMatch(
      /private@example|example.com\/private|2025/,
    );
    expect(record.content.en.biography?.en).toBe("Visible bio");
    expect(
      projectMemberPublication(data, { ...context, consent: false }),
    ).toBeNull();
  });
  it("supports explicit withdrawal without deleting other approved people", () => {
    const first = reconcilePeople(peopleRecords, [
      { id: context.publicId, record: publication() },
    ]);
    expect(
      reconcilePeople(first, [{ id: context.publicId, record: null }]),
    ).toEqual(reconcilePeople(peopleRecords));
  });
  it("rejects draft records, mismatched/duplicate IDs, blanks and invalid profiles", () => {
    const record = publication();
    expect(() =>
      reconcilePeople(
        [],
        [{ id: record.id, record: { ...record, state: "draft" } }],
      ),
    ).toThrow();
    expect(() => reconcilePeople([], [{ id: "other", record }])).toThrow();
    expect(() =>
      reconcilePeople(
        [],
        [
          { id: record.id, record },
          { id: record.id, record },
        ],
      ),
    ).toThrow();
    expect(() =>
      projectMemberPublication({ ...draft(), name: " " }, context),
    ).toThrow();
    expect(() =>
      projectMemberPublication(draft(), { ...context, publicId: " " }),
    ).toThrow();
  });
  it("does not trust a published member feed to overwrite the professor", () => {
    const professor = peopleRecords.find(
      (p) => p.group === "principal-investigator",
    )!;
    expect(() =>
      reconcilePeople(peopleRecords, [{ id: professor.id, record: null }]),
    ).toThrow();
    expect(() =>
      reconcilePeople(peopleRecords, [
        { id: professor.id, record: { ...publication(), id: professor.id } },
      ]),
    ).toThrow();
  });
});
