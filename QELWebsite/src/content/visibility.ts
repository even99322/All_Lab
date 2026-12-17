import type { ContentState } from "./schema/content";

const publishableStates = new Set(["verified", "published"]);
type VisibilityRecord = Readonly<{
  state: ContentState;
  visible: boolean;
}>;

/** Preview may show labeled drafts; public builds only receive reviewed records. */
export function isContentDisplayable<T extends VisibilityRecord>(
  record: T,
  allowPreview = import.meta.env.DEV,
): boolean {
  return (
    record.visible && (allowPreview || publishableStates.has(record.state))
  );
}

export function selectDisplayableContent<T extends VisibilityRecord>(
  records: readonly T[],
  allowPreview = import.meta.env.DEV,
): T[] {
  return records.filter((record) => isContentDisplayable(record, allowPreview));
}
