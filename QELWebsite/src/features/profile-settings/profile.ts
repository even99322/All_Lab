import type { PersonRecord, PeopleGroup } from "../../content/schema/people";
import { isMediaUrl } from "../../services/webData";
export const PROFILE_KEY = "qel-profile-draft-v1";
export const stages = [
  "undergraduate",
  "master-student",
  "phd-student",
  "postdoc",
  "alumni",
] as const;
export type Stage = (typeof stages)[number];
export const stageLabels: Record<Stage, readonly [string, string]> = {
  undergraduate: ["Undergraduate student", "大學部學生"],
  "master-student": ["Master's student", "碩士班學生"],
  "phd-student": ["Doctoral student", "博士班學生"],
  postdoc: ["Postdoctoral researcher", "博士後研究員"],
  alumni: ["Alumni", "校友"],
};
export type Visibility = {
  avatar: boolean;
  bio: boolean;
  interests: boolean;
  email: boolean;
  links: boolean;
  years: boolean;
};
export type ProfileDraft = {
  name: string;
  englishName: string;
  stage: Stage;
  program: string;
  bio: string;
  interests: string;
  email: string;
  website: string;
  github: string;
  joinedYear: string;
  graduatedYear: string;
  avatar: string;
  /** Keys (see `extraKey`) of the approved card's other icons the member hid. */
  hideOther?: string;
  visible: Visibility;
};
export type ProfileRecord = {
  schemaVersion: 1;
  revision: number;
  updatedAt: string;
  data: ProfileDraft;
};
export type ProfileIssue =
  "validation" | "corrupt" | "version" | "storage" | "conflict" | "avatar";
export class ProfileError extends Error {
  constructor(public code: ProfileIssue) {
    super(code);
  }
}
export const emptyProfile = (): ProfileDraft => ({
  name: "",
  englishName: "",
  stage: "master-student",
  program: "",
  bio: "",
  interests: "",
  email: "",
  website: "",
  github: "",
  joinedYear: "",
  graduatedYear: "",
  avatar: "",
  hideOther: "",
  visible: {
    avatar: true,
    bio: true,
    interests: true,
    email: false,
    links: false,
    years: false,
  },
});
export const emptyRecord = (): ProfileRecord => ({
  schemaVersion: 1,
  revision: 0,
  updatedAt: "",
  data: emptyProfile(),
});
export function safeLink(value: string) {
  if (!value) return true;
  try {
    const u = new URL(value);
    return (
      u.protocol === "https:" && !!u.hostname && !u.username && !u.password
    );
  } catch {
    return false;
  }
}
export function safeAvatar(value: string) {
  if (!value) return true;
  // Uploaded through the NAS gateway (signed-in settings).
  if (isMediaUrl(value)) return true;
  if (
    value.length > 710000 ||
    !/^data:image\/(png|jpeg|webp);base64,[A-Za-z0-9+/]+={0,2}$/.test(value)
  )
    return false;
  try {
    const raw = atob(value.split(",")[1]!);
    return value.startsWith("data:image/png;")
      ? raw.startsWith("\x89PNG\r\n\x1a\n")
      : value.startsWith("data:image/jpeg;")
        ? raw.startsWith("\xff\xd8\xff")
        : raw.startsWith("RIFF") && raw.slice(8, 12) === "WEBP";
  } catch {
    return false;
  }
}
export function validateProfile(value: unknown): ProfileDraft {
  if (!value || typeof value !== "object") throw new ProfileError("validation");
  const d = value as ProfileDraft;
  const caps = {
    name: 80,
    englishName: 100,
    program: 160,
    bio: 600,
    interests: 300,
    email: 200,
    website: 400,
    github: 400,
    joinedYear: 4,
    graduatedYear: 4,
    // base64 data URL of a 1 MB image plus its prefix
    avatar: 1_400_000,
    hideOther: 1200,
  };
  for (const [key, limit] of Object.entries(caps)) {
    const v = d[key as keyof typeof caps];
    // saved before hideOther existed
    const s = v === undefined && key === "hideOther" ? "" : v;
    if (typeof s !== "string" || s.length > limit)
      throw new ProfileError("validation");
  }
  if (
    !d.name.trim() ||
    !stages.includes(d.stage) ||
    !d.visible ||
    Object.keys(emptyProfile().visible).some(
      (k) => typeof d.visible[k as keyof Visibility] !== "boolean",
    )
  )
    throw new ProfileError("validation");
  if (
    (d.email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(d.email)) ||
    !safeLink(d.website) ||
    !safeLink(d.github) ||
    !safeAvatar(d.avatar)
  )
    throw new ProfileError("validation");
  const validYear = (y: string) =>
    !y || (/^\d{4}$/.test(y) && +y >= 1900 && +y <= 2100);
  if (
    !validYear(d.joinedYear) ||
    !validYear(d.graduatedYear) ||
    (d.joinedYear && d.graduatedYear && +d.graduatedYear < +d.joinedYear)
  )
    throw new ProfileError("validation");
  const clean = emptyProfile();
  for (const key of Object.keys(caps) as (keyof typeof caps)[])
    clean[key] = (d[key] ?? "").trim();
  clean.stage = d.stage;
  clean.visible = { ...d.visible };
  return clean;
}
export function readProfile(
  storage: Pick<Storage, "getItem"> = localStorage,
): ProfileRecord {
  let raw: string | null;
  try {
    raw = storage.getItem(PROFILE_KEY);
  } catch {
    throw new ProfileError("storage");
  }
  if (raw === null) return emptyRecord();
  try {
    const r = JSON.parse(raw) as ProfileRecord;
    if (r.schemaVersion !== 1) throw new ProfileError("version");
    if (
      !Number.isInteger(r.revision) ||
      r.revision < 1 ||
      typeof r.updatedAt !== "string" ||
      !Number.isFinite(Date.parse(r.updatedAt))
    )
      throw new ProfileError("corrupt");
    return { ...r, data: validateProfile(r.data) };
  } catch (e) {
    if (e instanceof ProfileError && e.code === "version") throw e;
    throw new ProfileError("corrupt");
  }
}
export function saveProfile(
  data: ProfileDraft,
  revision: number,
  storage: Pick<Storage, "getItem" | "setItem"> = localStorage,
): ProfileRecord {
  const valid = validateProfile(data),
    latest = readProfile(storage);
  if (latest.revision !== revision) throw new ProfileError("conflict");
  const record: ProfileRecord = {
    schemaVersion: 1,
    revision: revision + 1,
    updatedAt: new Date().toISOString(),
    data: valid,
  };
  try {
    storage.setItem(PROFILE_KEY, JSON.stringify(record));
  } catch {
    throw new ProfileError("storage");
  }
  return record;
}
/** Draft adapter reuses the exact public card without changing the public People registry. */
export function previewRecord(d: ProfileDraft, zh: boolean): PersonRecord {
  const local = (s: string) => ({ en: s, "zh-TW": s }),
    name = local(d.name.trim() || (zh ? "你的姓名" : "Your name")),
    details = [];
  if (d.visible.email && d.email) details.push(local(d.email));
  if (d.visible.years && d.joinedYear)
    details.push(local((zh ? "加入 QEL · " : "Joined QEL · ") + d.joinedYear));
  const profile = {
    name,
    secondaryName: d.englishName ? local(d.englishName) : undefined,
    role: { en: stageLabels[d.stage][0], "zh-TW": stageLabels[d.stage][1] },
    degree: d.program ? local(d.program) : undefined,
    biography: d.visible.bio && d.bio ? local(d.bio) : undefined,
    researchInterests: d.visible.interests
      ? d.interests
          .split(/[,，、\n]/)
          .map((s) => s.trim())
          .filter(Boolean)
          .slice(0, 8)
          .map(local)
      : [],
    otherDetails: details,
    graduatedYear:
      d.visible.years && /^\d{4}$/.test(d.graduatedYear)
        ? +d.graduatedYear
        : undefined,
    portrait:
      d.visible.avatar && safeAvatar(d.avatar) && d.avatar
        ? { src: d.avatar, alt: name, fit: "cover" as const }
        : undefined,
    links: d.visible.links
      ? [
          ...(d.website && safeLink(d.website)
            ? [
                {
                  label: local(zh ? "個人網站" : "Website"),
                  href: d.website,
                  platform: "website" as const,
                },
              ]
            : []),
          ...(d.github && safeLink(d.github)
            ? [
                {
                  label: local("GitHub"),
                  href: d.github,
                  platform: "github" as const,
                },
              ]
            : []),
        ]
      : [],
  };
  return {
    id: "local-profile-preview",
    group: d.stage as PeopleGroup,
    state: "draft",
    visible: false,
    displayOrder: 0,
    content: { en: profile, "zh-TW": profile },
  };
}
const STAGE_SET = new Set<string>(stages);

/** Fill the settings form from the member's current public card (NAS list + saved edits). */
export function draftFromRecord(
  record: PersonRecord | null | undefined,
  fallbackName = "",
): ProfileDraft {
  const d = emptyProfile();
  if (!record) {
    d.name = fallbackName;
    return d;
  }
  const zh = record.content["zh-TW"],
    en = record.content.en;
  d.name = zh.name["zh-TW"] || zh.name.en || fallbackName;
  const alt =
    zh.secondaryName?.["zh-TW"] ||
    zh.secondaryName?.en ||
    (en.name.en !== d.name ? en.name.en : "") ||
    zh.romanizedName ||
    "";
  d.englishName = alt;
  if (STAGE_SET.has(record.group)) d.stage = record.group as Stage;
  d.program = zh.degree?.["zh-TW"] ?? "";
  d.bio = zh.biography?.["zh-TW"] ?? "";
  d.interests = (zh.researchInterests ?? [])
    .map((x) => x["zh-TW"])
    .filter(Boolean)
    .join("、");
  const links = [...(zh.links ?? []), ...(zh.other ?? [])];
  for (const l of links) {
    const href = l.href ?? "";
    if (!href.startsWith("https://")) continue;
    if (/github\.com/i.test(href) || l.platform === "github") d.github ||= href;
    else if (l.platform === "website" || l.platform === "custom")
      d.website ||= href;
  }
  d.joinedYear = zh.joinedYear ? String(zh.joinedYear) : "";
  d.graduatedYear = zh.graduatedYear ? String(zh.graduatedYear) : "";
  const src = zh.portrait?.src ?? "";
  d.avatar = isMediaUrl(src) ? src : "";
  // Same defaults as a new profile; keep showing what the card already shows.
  d.visible = {
    ...d.visible,
    links: !!(d.website || d.github),
    years: !!(d.joinedYear || d.graduatedYear),
  };
  return d;
}

type CardLink = NonNullable<PersonRecord["content"]["en"]["links"]>[number];
type CardOther = NonNullable<PersonRecord["content"]["en"]["other"]>[number];
/** Website and GitHub icons are edited by the two link fields. */
const managed = (l: { href?: string; platform?: string }) =>
  l.platform === "github" ||
  l.platform === "website" ||
  l.platform === "custom" ||
  /github\.com/i.test(l.href ?? "");
export const extraKey = (l: { href?: string; platform?: string }, i: number) =>
  `${l.platform ?? "link"}|${l.href ?? "#" + i}`;
/** Icons on the approved card besides Website / GitHub (each can be hidden). */
export function extraIcons(
  base: PersonRecord | null | undefined,
): { key: string; label: string; platform: string }[] {
  const zh = base?.content["zh-TW"];
  return [...(zh?.links ?? []), ...(zh?.other ?? [])].flatMap((l, i) =>
    managed(l)
      ? []
      : [
          {
            key: extraKey(l, i),
            label: l.label["zh-TW"] || l.label.en || l.platform || "",
            platform: l.platform ?? "custom",
          },
        ],
  );
}
const hiddenSet = (d: ProfileDraft) =>
  new Set((d.hideOther ?? "").split("\n").filter(Boolean));

/**
 * Apply a member's saved settings to their public card. Fields the member left
 * empty keep the approved NAS card (portrait, other links); hidden fields are removed.
 */
export function mergeProfile(
  base: PersonRecord | null | undefined,
  d: ProfileDraft,
  id: string,
  group: PeopleGroup,
  displayOrder: number,
): PersonRecord {
  const p = previewRecord(d, true).content["zh-TW"];
  const merged = (loc: "en" | "zh-TW") => {
    const b = base?.content[loc];
    const out = { ...(b ?? p) } as typeof p;
    out.name =
      loc === "en" && d.englishName.trim()
        ? { en: d.englishName.trim(), "zh-TW": d.name.trim() }
        : p.name;
    out.secondaryName = p.secondaryName ?? b?.secondaryName;
    out.role = b && b.role && group === base?.group ? b.role : p.role;
    if (p.degree) out.degree = p.degree;
    out.biography = d.visible.bio ? (p.biography ?? b?.biography) : undefined;
    out.researchInterests = d.visible.interests
      ? p.researchInterests?.length
        ? p.researchInterests
        : b?.researchInterests
      : [];
    if (p.otherDetails?.length) out.otherDetails = p.otherDetails;
    if (d.visible.years) {
      if (/^\d{4}$/.test(d.joinedYear)) out.joinedYear = +d.joinedYear;
      if (/^\d{4}$/.test(d.graduatedYear)) out.graduatedYear = +d.graduatedYear;
    }
    if (!d.visible.avatar) {
      out.portrait = undefined;
      out.portraitVariants = undefined;
    } else if (p.portrait) {
      out.portrait = p.portrait;
      out.portraitVariants = undefined;
    }
    // Website / GitHub come only from the member's two link fields; the
    // approved card's other icons stay unless the member hid them.
    const hidden = hiddenSet(d);
    const bl = b?.links ?? [],
      bo = b?.other ?? [];
    const keep = <T extends CardLink | CardOther>(l: T, i: number) =>
      !managed(l) && !hidden.has(extraKey(l, i));
    out.links = [
      ...(d.visible.links ? (p.links ?? []) : []),
      ...bl.filter(keep),
    ];
    out.other = bo.filter((l, i) => keep(l, bl.length + i));
    return out;
  };
  return {
    id,
    group,
    state: "published",
    visible: true,
    displayOrder,
    content: { en: merged("en"), "zh-TW": merged("zh-TW") },
  };
}

/** Avatar uploads are capped at 1 MB (decimal, as elsewhere on the site). */
export const AVATAR_MAX_BYTES = 1_000_000;
export async function readAvatar(file: File): Promise<string> {
  if (!file.size || file.size > AVATAR_MAX_BYTES)
    throw new ProfileError("avatar");
  const data = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new ProfileError("avatar"));
    reader.onload = () => resolve(String(reader.result));
    reader.readAsDataURL(file);
  });
  if (!safeAvatar(data)) throw new ProfileError("avatar");
  await new Promise<void>((resolve, reject) => {
    const img = new Image();
    img.onload = () =>
      img.naturalWidth > 0 &&
      img.naturalWidth <= 4096 &&
      img.naturalHeight <= 4096
        ? resolve()
        : reject(new ProfileError("avatar"));
    img.onerror = () => reject(new ProfileError("avatar"));
    img.src = data;
  });
  return data;
}
