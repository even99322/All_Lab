import type { Locale } from "../i18n/resources";
import type { PersonRecord } from "./schema/people";
import { selectDisplayableContent } from "./visibility";

/** Public identifiers only. Provider UIDs, emails and account roles do not belong here.
 * Future server snapshots must authorize ownership and publish consent BEFORE this boundary.
 * A null record is an explicit withdrawal; omission preserves the approved source roster.
 */
export type PublicDirectoryUpdate = Readonly<{
  id: string;
  record: PersonRecord | null;
}>;

/** Do not match names: two people may share a name, and one person may change theirs. */
export function reconcilePeople(
  roster: readonly PersonRecord[],
  updates: readonly PublicDirectoryUpdate[] = [],
): PersonRecord[] {
  const byId = new Map(roster.map((record) => [record.id, record]));
  const seen = new Set<string>();
  for (const update of updates) {
    if (!update.id.trim() || seen.has(update.id))
      throw new Error("Invalid or duplicate directory identity");
    seen.add(update.id);
    if (byId.get(update.id)?.group === "principal-investigator")
      throw new Error("Protected directory identity");
    if (update.record === null) {
      byId.delete(update.id);
      continue;
    }
    if (
      update.record.id !== update.id ||
      update.record.state !== "published" ||
      !Number.isFinite(update.record.displayOrder) ||
      !update.record.content.en.name.en.trim() ||
      !update.record.content["zh-TW"].name["zh-TW"].trim() ||
      update.record.group === "principal-investigator"
    )
      throw new Error("Invalid published member record");
    byId.set(update.id, update.record);
  }
  return selectDisplayableContent([...byId.values()], false).sort(
    (a, b) => a.displayOrder - b.displayOrder || a.id.localeCompare(b.id),
  );
}

/** Missing portraits do not mean missing people. Only nameless entries are excluded. */
export function namedPeople(records: readonly PersonRecord[], locale: Locale) {
  return records.filter((record) => record.content[locale].name[locale].trim());
}
