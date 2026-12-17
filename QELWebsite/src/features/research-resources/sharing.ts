import type { ThesisDegree, ThesisDraft, ThesisSharing } from "./types";

export const privateSharing = (): ThesisSharing => ({
  visibility: "private",
  consentedAt: null,
});
export function isConsentTimestamp(value: unknown): value is string {
  return (
    typeof value === "string" &&
    /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(value) &&
    Number.isFinite(Date.parse(value)) &&
    new Date(value).toISOString() === value
  );
}
export function validSharing(value: unknown): value is ThesisSharing {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const v = value as Record<string, unknown>;
  if (
    ![2, 3].includes(Object.keys(v).length) ||
    Object.keys(v).some(
      (key) => !["visibility", "consentedAt", "pdfConsent"].includes(key),
    ) ||
    !("visibility" in v) ||
    !("consentedAt" in v)
  )
    return false;
  if ("pdfConsent" in v) {
    const pdf = v.pdfConsent as Record<string, unknown> | null;
    if (
      !pdf ||
      typeof pdf !== "object" ||
      Array.isArray(pdf) ||
      Object.keys(pdf).sort().join(",") !== "allowed,consentedAt" ||
      typeof pdf.allowed !== "boolean" ||
      (pdf.allowed
        ? v.visibility !== "bibliography" ||
          !isConsentTimestamp(pdf.consentedAt)
        : pdf.consentedAt !== null)
    )
      return false;
  }
  return v.visibility === "private"
    ? v.consentedAt === null
    : v.visibility === "bibliography" && isConsentTimestamp(v.consentedAt);
}
export function sharingOf(record: { sharing?: ThesisSharing }): ThesisSharing {
  return validSharing(record.sharing) ? record.sharing : privateSharing();
}
export type PublicThesisBibliography = {
  id: string;
  title: string;
  author: string;
  degree: ThesisDegree;
  date: string;
  consentedAt: string;
  publishedAt: string;
};
export type BibliographyRequest = {
  format: "qel-thesis-publication-request";
  version: 2;
  requestedAt: string;
  pdfPermission: {
    allowed: boolean;
    consentedAt: string | null;
    documentSha256: string | null;
  };
} & (
  | { action: "publish"; record: Omit<PublicThesisBibliography, "publishedAt"> }
  | { action: "withdraw"; id: string }
);
/** Explicit whitelist: no PDF bytes, filename, private notes or cloud paths. PDF consent binds its document hash only when explicitly allowed. */
export function publicationRequest(draft: ThesisDraft): BibliographyRequest {
  const sharing = sharingOf(draft);
  const common = {
    format: "qel-thesis-publication-request" as const,
    version: 2 as const,
    pdfPermission: {
      allowed: sharing.pdfConsent?.allowed === true,
      consentedAt: sharing.pdfConsent?.allowed
        ? sharing.pdfConsent.consentedAt
        : null,
      documentSha256: sharing.pdfConsent?.allowed ? draft.sha256 : null,
    },
    requestedAt: new Date().toISOString(),
  };
  return sharing.visibility === "bibliography"
    ? {
        ...common,
        action: "publish",
        record: {
          id: draft.publicationId ?? draft.id,
          title: draft.title.replace(/\s+/g, " ").trim(),
          author: draft.author.replace(/\s+/g, " ").trim(),
          degree: draft.degree,
          date: draft.date,
          consentedAt: sharing.consentedAt!,
        },
      }
    : { ...common, action: "withdraw", id: draft.publicationId ?? draft.id };
}
