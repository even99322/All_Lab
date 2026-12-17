export type ThesisDegree = "undergraduate" | "master" | "doctorate";
export type TitleSource = "cover" | "metadata" | "manual";
export type ThesisSharing = {
  visibility: "private" | "bibliography";
  consentedAt: string | null;
  /** Separate permission for this PDF; absent legacy values mean no permission. */
  pdfConsent?: { allowed: boolean; consentedAt: string | null };
};
export type ThesisMetadata = {
  degree: ThesisDegree;
  title: string;
  author: string;
  date: string;
  notes: string;
  /** Missing on legacy records means private; never infer public consent. */
  sharing?: ThesisSharing;
};
export type CompressionReport = {
  originalBytes: number;
  outputBytes: number;
  imagesOptimized: number;
  method: "structure" | "images";
  completed: boolean;
};
export type ThesisDraft = ThesisMetadata & {
  id: string;
  /** Stable across backup restoration, independently of the local IndexedDB ID. */
  publicationId?: string;
  file: Blob;
  fileName: string;
  originalName: string;
  originalBytes: number;
  storedBytes: number;
  sha256: string;
  pageCount: number;
  titleSource: TitleSource;
  compression: CompressionReport | null;
  createdAt: string;
  updatedAt: string;
  storageStatus: "local-pending";
};
export type PublishedThesis = ThesisMetadata & {
  id: string;
  fileName?: string;
  bytes?: number;
  downloadUrl?: string;
  publishedAt: string;
};
export type PdfInspection = {
  pageCount: number;
  titleCandidates: string[];
  titleSource: "cover" | "metadata" | "none";
  hasText: boolean;
  cover: Blob | null;
};
export type PdfCompressionResult = {
  file: Blob;
  report: CompressionReport;
};
export type PdfJobOptions = {
  signal?: AbortSignal;
  onProgress?: (fraction: number) => void;
};
