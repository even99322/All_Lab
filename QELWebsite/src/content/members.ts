import type { PersonRecord } from "./schema/people";
import { siteContent } from "./siteContent";

/**
 * Current members and alumni come from the NAS website folder
 * (`site/content.json`), not from the public repository. See siteContent.ts.
 */
export const currentMembers: readonly PersonRecord[] =
  siteContent().currentMembers;
export const alumniMembers: readonly PersonRecord[] =
  siteContent().alumniMembers;
