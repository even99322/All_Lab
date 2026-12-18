import { describe, expect, it } from "vitest";
import { exampleContent } from "./exampleContent";
import { applyPeopleOverlay } from "./peopleOverlay";
import {
  emptyProfile,
  type ProfileDraft,
} from "../features/profile-settings/profile";

const draft = (
  patch: Partial<Omit<ProfileDraft, "visible">> & {
    visible?: Partial<ProfileDraft["visible"]>;
  },
): ProfileDraft => ({
  ...emptyProfile(),
  ...patch,
  visible: { ...emptyProfile().visible, ...(patch.visible ?? {}) },
});
const cur = exampleContent.currentMembers,
  alu = exampleContent.alumniMembers;

describe("people overlay from the NAS", () => {
  it("leaves the list alone when the gateway has nothing", () => {
    const r = applyPeopleOverlay(cur, alu, null);
    expect(r.current).toHaveLength(cur.length);
    expect(r.alumni).toHaveLength(alu.length);
  });
  it("applies a member's saved settings, keeps hidden fields off and keeps the group", () => {
    const id = cur[1]!.id;
    const r = applyPeopleOverlay(cur, alu, {
      version: 1,
      profiles: {
        [id]: {
          updatedAt: "2026-12-18T00:00:00Z",
          data: draft({
            name: "改過的名字",
            englishName: "Changed Name",
            stage: "phd-student",
            bio: "公開簡介",
            interests: "量子量測、微波",
            email: "",
            avatar: "/api/web/media/p-abc-0123456789abcdef.png",
            visible: { bio: true, interests: true, avatar: true },
          }),
        },
      },
      status: {},
      added: [],
      alumni: {},
    });
    const m = r.current.find((x) => x.id === id)!;
    expect(m.group).toBe(cur[1]!.group);
    expect(m.content["zh-TW"].name["zh-TW"]).toBe("改過的名字");
    expect(m.content.en.name.en).toBe("Changed Name");
    expect(m.content["zh-TW"].biography?.["zh-TW"]).toBe("公開簡介");
    expect(m.content["zh-TW"].researchInterests).toHaveLength(2);
    expect(m.content["zh-TW"].portrait?.src).toBe(
      "/api/web/media/p-abc-0123456789abcdef.png",
    );
    expect(m.state).toBe("published");
  });
  it("adds new members, moves graduates to alumni and applies alumni-card edits", () => {
    const gone = cur[2]!.id;
    const r = applyPeopleOverlay(cur, alu, {
      version: 1,
      profiles: {
        "m-new01": {
          updatedAt: "",
          data: draft({ name: "新成員", stage: "master-student" }),
        },
      },
      status: { [gone]: "alumni" },
      added: ["m-new01"],
      alumni: {
        [alu[1]!.id]: {
          photo: "/api/web/media/a-1-0123456789abcdef.jpg",
          tag: "愛喝咖啡",
          graduatedYear: "2024",
          now: "示範公司",
          links: [{ label: "", url: "https://example.org/me" }],
        },
      },
    });
    expect(r.current.map((x) => x.id)).toContain("m-new01");
    expect(r.current.find((x) => x.id === "m-new01")!.group).toBe(
      "master-student",
    );
    expect(r.current.map((x) => x.id)).not.toContain(gone);
    const moved = r.alumni.find((x) => x.id === gone)!;
    expect(moved.group).toBe("alumni");
    const edited = r.alumni.find((x) => x.id === alu[1]!.id)!.content["zh-TW"];
    expect(edited.alumniTag?.["zh-TW"]).toBe("愛喝咖啡");
    expect(edited.affiliation?.["zh-TW"]).toBe("示範公司");
    expect(edited.portrait?.src).toBe(
      "/api/web/media/a-1-0123456789abcdef.jpg",
    );
    expect(edited.links?.[0]?.label["zh-TW"]).toBe("example.org");
  });
});
