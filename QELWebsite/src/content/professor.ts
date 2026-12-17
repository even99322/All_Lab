import type { PersonRecord } from "./schema/people";
import { siteContent } from "./siteContent";

/** Professor profile and contact details come from the NAS website folder. */
export const professorSources = {
  department: siteContent().links.professorPage ?? "",
} as const;
export const principalInvestigator: PersonRecord =
  siteContent().principalInvestigator;
