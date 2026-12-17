import { siteContent } from "../../content/siteContent";
import { approvedBibliographies } from "../research-resources/catalog";
import { posterEntries, readGlobalBibliography, thesisEntries } from "./model";

/** The Crossref snapshot lives in the NAS website folder (site/content.json). */
const snapshot = siteContent().literature;
export const globalLiterature = readGlobalBibliography(snapshot);
const library = siteContent().library;
export const publicThesisLiterature = thesisEntries(
  approvedBibliographies,
  library.files,
);
export const posterLiterature = posterEntries(library.posters, library.files);
export const literatureRecords = [
  ...globalLiterature,
  ...publicThesisLiterature,
  ...posterLiterature,
];
export const literatureCollectedAt = snapshot.generatedAt;
