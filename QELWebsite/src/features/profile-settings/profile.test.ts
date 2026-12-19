import { afterEach, describe, expect, it, vi } from "vitest";
import {
  emptyProfile,
  previewRecord,
  PROFILE_KEY,
  readProfile,
  saveProfile,
  validateProfile,
  safeAvatar,
  safeLink,
  readAvatar,
  AVATAR_MAX_BYTES,
} from "./profile";
import { PHOTO_MAX_BYTES } from "../alumni-editor/alumniCards";
const draft = () => ({
  ...emptyProfile(),
  name: "研究成員",
  englishName: "Local Researcher",
  bio: "A local biography",
  email: "member@example.org",
  website: "https://example.org",
  joinedYear: "2024",
});
afterEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
});
it("saves and reloads a real local profile without modifying another module's data", () => {
  localStorage.setItem("qel-course-progress", "keep");
  const saved = saveProfile(draft(), 0);
  expect(readProfile()).toEqual(saved);
  expect(saved.revision).toBe(1);
  expect(saved.data.name).toBe("研究成員");
  expect(localStorage.getItem("qel-course-progress")).toBe("keep");
});
it("keeps email and links out of the preview until individually enabled", () => {
  const d = draft();
  let p = previewRecord(d, true).content["zh-TW"];
  expect(p.otherDetails).toEqual([]);
  expect(p.links).toEqual([]);
  d.visible.email = true;
  d.visible.links = true;
  d.visible.years = true;
  p = previewRecord(d, true).content["zh-TW"];
  expect(p.otherDetails?.map((x) => x["zh-TW"])).toEqual([
    "member@example.org",
    "加入 QEL · 2024",
  ]);
  expect(p.links?.[0]?.href).toBe("https://example.org");
  expect(previewRecord(d, true).visible).toBe(false);
});
it("does not turn the card stage into an account or publish the preview record", () => {
  const d = { ...draft(), stage: "alumni" as const, graduatedYear: "2026" };
  d.visible.years = true;
  const r = previewRecord(d, false);
  expect(r.group).toBe("alumni");
  expect(r.content.en.graduatedYear).toBe(2026);
  expect(r.state).toBe("draft");
  expect(r.visible).toBe(false);
});
it.each([
  "javascript:alert(1)",
  "data:text/html,test",
  "http://example.org",
  "https://user:password@example.org",
])("rejects unsafe public links: %s", (url) => {
  expect(safeLink(url)).toBe(false);
  expect(() => validateProfile({ ...draft(), website: url })).toThrow();
});
it("validates names, email, years and avatar protocols rather than accepting invalid draft data", () => {
  for (const data of [
    { name: " " },
    { email: "wrong" },
    { joinedYear: "2025", graduatedYear: "2024" },
    { joinedYear: "202" },
    { avatar: "https://example.org/photo.jpg" },
  ])
    expect(() => validateProfile({ ...draft(), ...data })).toThrow();
  expect(safeAvatar("data:image/svg+xml;base64,PHN2Zz4=")).toBe(false);
});
it("keeps the last saved profile after a quota failure", () => {
  const saved = saveProfile(draft(), 0);
  const storage = {
    getItem: () => JSON.stringify(saved),
    setItem: () => {
      throw new DOMException("Full", "QuotaExceededError");
    },
  };
  expect(() =>
    saveProfile({ ...draft(), name: "Unsaved" }, 1, storage),
  ).toThrow();
  expect(readProfile().data.name).toBe("研究成員");
});
it("detects a newer revision rather than overwriting another tab's save", () => {
  saveProfile(draft(), 0);
  expect(() => saveProfile({ ...draft(), name: "Stale" }, 0)).toThrow();
  expect(readProfile().data.name).toBe("研究成員");
});
it.each(['{"schemaVersion":99}', "not-json", "null"])(
  "does not overwrite an incompatible or corrupt record: %s",
  (raw) => {
    localStorage.setItem(PROFILE_KEY, raw);
    expect(() => readProfile()).toThrow();
    expect(() => saveProfile(draft(), 0)).toThrow();
    expect(localStorage.getItem(PROFILE_KEY)).toBe(raw);
  },
);
it("caps avatar and alumni photo uploads at 1 MB", async () => {
  expect(AVATAR_MAX_BYTES).toBe(1_000_000);
  expect(PHOTO_MAX_BYTES).toBe(1_000_000);
  const big = new File([new Uint8Array(AVATAR_MAX_BYTES + 1)], "a.png", {
    type: "image/png",
  });
  await expect(readAvatar(big)).rejects.toMatchObject({ code: "avatar" });
});

describe("signed-in settings start from the member's card", () => {
  it("prefills the form from the current card and accepts uploaded avatars", async () => {
    const { draftFromRecord, safeAvatar, validateProfile } =
      await import("./profile");
    const { exampleContent } = await import("../../content/exampleContent");
    const card = exampleContent.currentMembers[1]!;
    const d = draftFromRecord(card, "備用名字");
    expect(d.name).toBe(card.content["zh-TW"].name["zh-TW"]);
    expect(d.stage).toBe(card.group);
    expect(draftFromRecord(null, "新同學").name).toBe("新同學");
    expect(safeAvatar("/api/web/media/p-x-0123456789abcdef.webp")).toBe(true);
    expect(safeAvatar("/api/web/media/../secret.png")).toBe(false);
    expect(
      validateProfile({
        ...d,
        avatar: "/api/web/media/p-x-0123456789abcdef.webp",
      }).avatar,
    ).toBe("/api/web/media/p-x-0123456789abcdef.webp");
  });
});
describe("card icons after saving settings", () => {
  it("shows GitHub once and lets the member hide the card's other icons", async () => {
    const { draftFromRecord, mergeProfile, extraIcons, validateProfile } =
      await import("./profile");
    const { exampleContent } = await import("../../content/exampleContent");
    const src = exampleContent.currentMembers[1]!;
    const zh = src.content["zh-TW"];
    const prof = {
      ...zh,
      links: [
        {
          label: { en: "GitHub", "zh-TW": "GitHub" },
          href: "https://github.com/example",
          platform: "github" as const,
        },
      ],
      other: [
        {
          label: { en: "GitHub", "zh-TW": "GitHub" },
          platform: "github" as const,
        },
        { label: { en: "Game", "zh-TW": "遊戲" }, platform: "game" as const },
      ],
    };
    const base = { ...src, content: { en: prof, "zh-TW": prof } };
    const d = draftFromRecord(base, "");
    expect(d.github).toBe("https://github.com/example");
    const icons = (r: { content: typeof src.content }) => [
      ...(r.content["zh-TW"].links ?? []).map((l) => l.platform),
      ...(r.content["zh-TW"].other ?? []).map((l) => l.platform),
    ];
    expect(icons(mergeProfile(base, d, base.id, base.group, 0))).toEqual([
      "github",
      "game",
    ]);
    const extras = extraIcons(base);
    expect(extras.map((x) => x.label)).toEqual(["遊戲"]);
    const hidden = validateProfile({ ...d, hideOther: extras[0]!.key });
    expect(icons(mergeProfile(base, hidden, base.id, base.group, 0))).toEqual([
      "github",
    ]);
    // links switched off: no GitHub, other icons stay
    expect(
      icons(
        mergeProfile(
          base,
          { ...d, visible: { ...d.visible, links: false } },
          base.id,
          base.group,
          0,
        ),
      ),
    ).toEqual(["game"]);
    // settings saved before hideOther existed still load
    const old: Partial<typeof d> = { ...d };
    delete old.hideOther;
    expect(validateProfile(old).hideOther).toBe("");
  });
});
