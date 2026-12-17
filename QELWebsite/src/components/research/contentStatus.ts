import type { ContentState } from "../../content/schema/content";
import type { TranslationKey } from "../../i18n/resources";
import type { IconName } from "../primitives/Icon";

export const contentStateKeys = {
  pending: "editorial.statusPending",
  draft: "editorial.statusDraft",
  verified: "editorial.statusVerified",
  published: "editorial.statusPublished",
} satisfies Record<ContentState, TranslationKey>;

export function contentStateVariant(state: ContentState) {
  return state === "verified" || state === "published" ? "success" : "warning";
}

export function contentStateIcon(state: ContentState): IconName {
  return state === "verified" || state === "published" ? "check" : "clock";
}
