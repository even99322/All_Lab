import type { PublishedThesis } from "./types";
import fallback from "./approved-bibliography.json";
import { readApprovedTheses } from "../literature-index/model";
import { siteContent } from "../../content/siteContent";

/**
 * Both public and workspace views use the same staff-published metadata: the
 * thesis files the NAS website folder holds (`/api/web/library`), falling back
 * to the bundled (empty) registry.
 */
const library = siteContent().library;
const fromNas = readApprovedTheses(library);
export const approvedBibliographies = fromNas.length
  ? fromNas
  : readApprovedTheses(fallback);
export const publishedTheses: readonly PublishedThesis[] =
  approvedBibliographies.map((record) => {
    const file = library.files[record.id];
    return {
      ...record,
      notes: "",
      sharing: { visibility: "bibliography", consentedAt: record.consentedAt },
      ...(file
        ? { fileName: file.name, bytes: file.bytes, downloadUrl: file.url }
        : {}),
    };
  });

/** No account, credential or fabricated link is embedded in this configuration. */
export const megaConnection: {
  status: "unconfigured";
  folderUrl: string | null;
} = { status: "unconfigured", folderUrl: null };
