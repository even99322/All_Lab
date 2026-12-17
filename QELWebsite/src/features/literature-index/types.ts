export const topicIds = [
  "magnonics",
  "non-hermitian",
  "scattering",
  "waveguide-qed",
  "superconducting",
] as const;
export type LiteratureTopic = (typeof topicIds)[number];
export type LiteratureEntry = {
  id: string;
  source: "global" | "theses" | "posters";
  title: string;
  authors: readonly string[];
  venue: string | null;
  year: number;
  date: string;
  doi: string | null;
  url: string | null;
  topicIds: readonly LiteratureTopic[];
  degree: "undergraduate" | "master" | "doctorate" | null;
  /** Lab files on the NAS (theses, posters): opening them needs a lab sign-in. */
  fileUrl?: string | null;
};
export type LiteratureFilters = {
  source: "all" | "global" | "theses" | "posters";
  query: string;
  topic: LiteratureTopic | "all";
  degree: "all" | "undergraduate" | "master" | "doctorate";
  year: string;
  sort: "year-desc" | "year-asc" | "title";
};
export const defaultLiteratureFilters: LiteratureFilters = {
  source: "all",
  query: "",
  topic: "all",
  degree: "all",
  year: "all",
  sort: "year-desc",
};
