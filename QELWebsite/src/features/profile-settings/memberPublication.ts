import type { PersonRecord } from "../../content/schema/people";
import {
  previewRecord,
  validateProfile,
  type ProfileDraft,
  type Stage,
} from "./profile";

export type MemberPublicationContext = Readonly<{
  publicId: string;
  /** Staff-managed member category, never a browser-selected authorization role. */
  group: Stage;
  displayOrder: number;
  consent: boolean;
}>;

/** Pure projection ONLY: no authentication, registration, storage or public write.
 * The future trusted service must verify invite/session/ownership before calling it.
 * Serialize the RESULT, never the source draft, to the public directory endpoint.
 */
export function projectMemberPublication(
  data: ProfileDraft,
  context: MemberPublicationContext,
): PersonRecord | null {
  if (!context.publicId.trim() || !Number.isFinite(context.displayOrder))
    throw new Error("Invalid public member identity");
  const valid = validateProfile({ ...data, stage: context.group });
  if (!context.consent) return null;
  const record = previewRecord(valid, false);
  return {
    ...record,
    id: context.publicId,
    group: context.group,
    state: "published",
    visible: true,
    displayOrder: context.displayOrder,
  };
}
