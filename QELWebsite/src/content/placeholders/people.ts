import type { PersonRecord } from "../schema/people";
import { principalInvestigator } from "../professor";
import { currentMembers, alumniMembers } from "../members";

/**
 * Preserve source-verified PI data and explicitly supplied member information.
 * Other identities and profile details await the user's content.
 */
export const peopleRecords: readonly PersonRecord[] = [
  principalInvestigator,
  ...currentMembers,
  ...alumniMembers,
];
