import type { PeopleGroup, PersonRecord } from "./schema/people";
import type { PeopleOverlay } from "../services/webData";
import { isMediaUrl } from "../services/webData";
import { mergeProfile, stages } from "../features/profile-settings/profile";

const CURRENT_GROUPS = new Set<string>(stages.filter((s) => s !== "alumni"));
const local = (s: string) => ({ en: s, "zh-TW": s });

function hostLabel(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

/** Alumni card fields edited by the shared alumni account. */
function applyAlumni(
  r: PersonRecord,
  f: PeopleOverlay["alumni"][string] | undefined,
): PersonRecord {
  if (!f) return r;
  const one = (loc: "en" | "zh-TW") => {
    const c = { ...r.content[loc] };
    if (f.photo && isMediaUrl(f.photo)) {
      c.portrait = { src: f.photo, alt: c.name, fit: "cover" };
      c.portraitVariants = undefined;
    }
    if (/^\d{4}$/.test(f.graduatedYear)) c.graduatedYear = +f.graduatedYear;
    c.alumniTag = f.tag ? local(f.tag) : undefined;
    c.affiliation = f.now ? local(f.now) : c.affiliation;
    if (f.links.length)
      c.links = f.links.map((l) => ({
        label: local(l.label || hostLabel(l.url)),
        href: l.url,
      }));
    return c;
  };
  return { ...r, content: { en: one("en"), "zh-TW": one("zh-TW") } };
}

/**
 * Members' saved settings, graduations and alumni-card edits from the NAS
 * (`GET /api/web/people`), applied on top of the approved NAS list.
 */
export function applyPeopleOverlay(
  current: readonly PersonRecord[],
  alumni: readonly PersonRecord[],
  overlay: unknown,
): { current: PersonRecord[]; alumni: PersonRecord[] } {
  const ov = overlay as PeopleOverlay | null;
  if (!ov || ov.version !== 1 || typeof ov.profiles !== "object")
    return { current: [...current], alumni: [...alumni] };
  const profiles = ov.profiles ?? {},
    status = ov.status ?? {},
    edits = ov.alumni ?? {};
  const outCur: PersonRecord[] = [],
    outAlu: PersonRecord[] = [];
  const withProfile = (
    r: PersonRecord | null,
    id: string,
    group: PeopleGroup,
    order: number,
  ) => {
    const p = profiles[id];
    if (!p) return r;
    try {
      return mergeProfile(r, p.data, id, group, order);
    } catch {
      return r;
    }
  };
  for (const r of current) {
    const graduated = status[r.id] === "alumni";
    const group: PeopleGroup = graduated ? "alumni" : r.group;
    const next = withProfile(r, r.id, group, r.displayOrder) ?? r;
    const placed = { ...next, group };
    if (graduated) outAlu.push(applyAlumni(placed, edits[r.id]));
    else outCur.push(placed);
  }
  for (const r of alumni)
    outAlu.push(
      applyAlumni(
        withProfile(r, r.id, "alumni", r.displayOrder) ?? r,
        edits[r.id],
      ),
    );
  // New members: no card on the NAS list yet, created by their first saved settings.
  let order = 1000;
  for (const id of ov.added ?? []) {
    const p = profiles[id];
    if (
      !p ||
      outCur.some((r) => r.id === id) ||
      outAlu.some((r) => r.id === id)
    )
      continue;
    const graduated = status[id] === "alumni";
    const group: PeopleGroup = graduated
      ? "alumni"
      : CURRENT_GROUPS.has(p.data.stage)
        ? (p.data.stage as PeopleGroup)
        : "master-student";
    const rec = withProfile(null, id, group, order++);
    if (!rec) continue;
    if (graduated) outAlu.push(applyAlumni(rec, edits[id]));
    else outCur.push(rec);
  }
  return { current: outCur, alumni: outAlu };
}
