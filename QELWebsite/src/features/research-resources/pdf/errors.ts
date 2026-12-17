export type PdfErrorCode =
  "invalid" | "encrypted" | "signed" | "unsupported" | "cancelled" | "failed";

export class PdfProcessingError extends Error {
  readonly code: PdfErrorCode;

  constructor(code: PdfErrorCode, message: string = code) {
    super(message);
    this.name = "PdfProcessingError";
    this.code = code;
  }
}

export const PDF_MAX_INPUT_BYTES = 100_000_000;
export const PDF_JOB_TIMEOUT_MS = 75_000;

export function checkPdfJob(signal?: AbortSignal): void {
  if (signal?.aborted) throw new PdfProcessingError("cancelled");
}

export function checkPdfHeader(bytes: Uint8Array): void {
  const prefix = new TextDecoder("latin1").decode(bytes.subarray(0, 1024));
  if (!/%PDF-(?:1\.\d|2\.0)/.test(prefix)) {
    throw new PdfProcessingError("invalid", "Missing PDF header");
  }
  if (bytes.byteLength > PDF_MAX_INPUT_BYTES) {
    throw new PdfProcessingError(
      "unsupported",
      "PDF exceeds 100 MB processing limit",
    );
  }
}

export function asPdfError(error: unknown): PdfProcessingError {
  if (error instanceof PdfProcessingError) return error;
  if (error instanceof Error) {
    if (/password|encrypt/i.test(error.name + error.message)) {
      return new PdfProcessingError("encrypted");
    }
    if (/abort|cancel/i.test(error.name)) {
      return new PdfProcessingError("cancelled");
    }
  }
  return new PdfProcessingError("invalid");
}
