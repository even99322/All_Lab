import type { PDFDocumentProxy } from "pdfjs-dist";
import workerUrl from "pdfjs-dist/legacy/build/pdf.worker.min.mjs?url";
import type {
  CompressionReport,
  PdfCompressionResult,
  PdfInspection,
  PdfJobOptions,
} from "./types";
import {
  asPdfError,
  checkPdfHeader,
  checkPdfJob,
  PDF_JOB_TIMEOUT_MS,
  PDF_MAX_INPUT_BYTES,
  PdfProcessingError,
  type PdfErrorCode,
} from "./pdf/errors";
import {
  coverTitleCandidates,
  usefulMetadataTitle,
  type CoverTextItem,
} from "./pdf/title";

export { PdfProcessingError } from "./pdf/errors";

// Vite bundles each official decoder/font asset locally, with no CDN requests.
const binaryAssets = import.meta.glob<string>(
  [
    "/node_modules/pdfjs-dist/cmaps/*.bcmap",
    "/node_modules/pdfjs-dist/standard_fonts/*.{pfb,ttf}",
    "/node_modules/pdfjs-dist/wasm/*.wasm",
  ],
  { query: "?url", import: "default" },
);

class LocalPdfBinaryDataFactory {
  async fetch({
    kind,
    filename,
  }: {
    kind: string;
    filename: string;
  }): Promise<Uint8Array> {
    const directory = {
      cMapUrl: "cmaps",
      standardFontDataUrl: "standard_fonts",
      wasmUrl: "wasm",
    }[kind];
    if (!directory || !/^[\w.-]+$/.test(filename))
      throw new PdfProcessingError("unsupported");
    const load =
      binaryAssets[`/node_modules/pdfjs-dist/${directory}/${filename}`];
    if (!load)
      throw new PdfProcessingError(
        "unsupported",
        "Local PDF decoder asset unavailable",
      );
    const response = await fetch(await load(), { credentials: "omit" });
    if (!response.ok)
      throw new PdfProcessingError(
        "failed",
        "Local PDF decoder asset unavailable",
      );
    return new Uint8Array(await response.arrayBuffer());
  }
}

async function readFile(
  file: Blob,
  options: PdfJobOptions,
): Promise<Uint8Array> {
  checkPdfJob(options.signal);
  if (!file.size) throw new PdfProcessingError("invalid");
  if (file.size > PDF_MAX_INPUT_BYTES)
    throw new PdfProcessingError(
      "unsupported",
      "PDF exceeds 100 MB processing limit",
    );
  const bytes = new Uint8Array(await file.arrayBuffer());
  checkPdfJob(options.signal);
  checkPdfHeader(bytes);
  return bytes;
}

async function coverPreview(
  document: PDFDocumentProxy,
  signal?: AbortSignal,
): Promise<Blob | null> {
  if (typeof window === "undefined" || typeof HTMLCanvasElement === "undefined")
    return null;
  checkPdfJob(signal);
  const page = await document.getPage(1);
  const base = page.getViewport({ scale: 1 });
  const scale = Math.min(420 / base.width, 620 / base.height, 1.5);
  const viewport = page.getViewport({ scale });
  if (
    !Number.isFinite(viewport.width * viewport.height) ||
    viewport.width * viewport.height > 1_000_000
  )
    return null;
  const canvas = window.document.createElement("canvas");
  canvas.width = Math.max(1, Math.ceil(viewport.width));
  canvas.height = Math.max(1, Math.ceil(viewport.height));
  const task = page.render({ canvas, viewport, background: "#ffffff" });
  const abort = () => task.cancel();
  signal?.addEventListener("abort", abort, { once: true });
  try {
    await task.promise;
    checkPdfJob(signal);
    return await new Promise((resolve) =>
      canvas.toBlob(resolve, "image/webp", 0.85),
    );
  } finally {
    signal?.removeEventListener("abort", abort);
    canvas.width = 0;
    canvas.height = 0;
    page.cleanup();
  }
}

/** Read only a title candidate from the first three pages; never infer research contents. */
export async function inspectPdf(
  file: Blob,
  options: PdfJobOptions = {},
): Promise<PdfInspection> {
  const bytes = await readFile(file, options);
  const pdfjs = await import("pdfjs-dist/legacy/build/pdf.mjs");
  checkPdfJob(options.signal);
  pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;
  const loading = pdfjs.getDocument({
    data: bytes,
    enableXfa: false,
    useWorkerFetch: false,
    BinaryDataFactory: LocalPdfBinaryDataFactory,
    stopAtErrors: true,
    maxImageSize: 8_000_000,
    canvasMaxAreaInBytes: 16_000_000,
    verbosity: 0,
  });
  let rejectJob: ((reason: PdfProcessingError) => void) | undefined;
  const stopped = new Promise<never>((_, reject) => {
    rejectJob = reject;
  });
  const abort = () => {
    rejectJob?.(new PdfProcessingError("cancelled"));
    void loading.destroy();
  };
  const timer = setTimeout(() => {
    rejectJob?.(new PdfProcessingError("failed", "PDF inspection timed out"));
    void loading.destroy();
  }, PDF_JOB_TIMEOUT_MS);
  options.signal?.addEventListener("abort", abort, { once: true });
  try {
    const task = async (): Promise<PdfInspection> => {
      const document = await loading.promise;
      if (!document.numPages || document.numPages > 5000)
        throw new PdfProcessingError(
          "unsupported",
          "PDF page count outside processing budget",
        );
      options.onProgress?.(0.15);
      const metadata = await document.getMetadata();
      const metadataTitle = usefulMetadataTitle(
        (metadata.info as Record<string, unknown> | null)?.Title,
      );
      let candidates: string[] = [];
      let hasText = false;
      const count = Math.min(3, document.numPages);
      for (let number = 1; number <= count; number++) {
        checkPdfJob(options.signal);
        const page = await document.getPage(number);
        const content = await page.getTextContent();
        const items = content.items
          .filter(
            (
              item,
            ): item is CoverTextItem & {
              dir: string;
              width: number;
              fontName: string;
              hasEOL: boolean;
            } => "str" in item,
          )
          .slice(0, 20_000);
        hasText ||= items.some((item) => /\p{L}/u.test(item.str));
        // Prefer the first page with plausible title text; later content is only fallback.
        if (!candidates.length) candidates = coverTitleCandidates(items);
        page.cleanup();
        options.onProgress?.(0.15 + (number / count) * 0.55);
      }
      let cover: Blob | null = null;
      try {
        cover = await coverPreview(document, options.signal);
      } catch {
        checkPdfJob(options.signal);
      }
      options.onProgress?.(1);
      return {
        pageCount: document.numPages,
        titleCandidates: candidates.length
          ? candidates
          : metadataTitle
            ? [metadataTitle]
            : [],
        titleSource: candidates.length
          ? "cover"
          : metadataTitle
            ? "metadata"
            : "none",
        hasText,
        cover,
      };
    };
    return await Promise.race([task(), stopped]);
  } catch (error) {
    throw asPdfError(error);
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener("abort", abort);
    await loading.destroy();
  }
}

type WorkerReply =
  | { type: "progress"; fraction: number }
  | { type: "result"; bytes: ArrayBuffer; report: CompressionReport }
  | { type: "error"; code: PdfErrorCode; message: string };

/** targetBytes is a policy hint, never permission to sacrifice PDF fidelity. */
export async function compressPdf(
  file: Blob,
  options: PdfJobOptions & {
    targetBytes?: number;
    optimizeImages?: boolean;
  } = {},
): Promise<PdfCompressionResult> {
  const bytes = await readFile(file, options);
  if (typeof Worker === "undefined")
    throw new PdfProcessingError("unsupported", "Browser worker unavailable");
  return new Promise((resolve, reject) => {
    const worker = new Worker(
      new URL("./pdf/compression.worker.ts", import.meta.url),
      { type: "module" },
    );
    const cleanup = () => {
      clearTimeout(timer);
      options.signal?.removeEventListener("abort", abort);
      worker.terminate();
    };
    const fail = (error: PdfProcessingError) => {
      cleanup();
      reject(error);
    };
    const abort = () => fail(new PdfProcessingError("cancelled"));
    const timer = setTimeout(
      () => fail(new PdfProcessingError("failed", "PDF compression timed out")),
      PDF_JOB_TIMEOUT_MS,
    );
    options.signal?.addEventListener("abort", abort, { once: true });
    worker.onerror = () =>
      fail(new PdfProcessingError("failed", "PDF worker failed"));
    worker.onmessage = (event: MessageEvent<WorkerReply>) => {
      if (event.data.type === "progress")
        options.onProgress?.(event.data.fraction);
      else if (event.data.type === "error")
        fail(new PdfProcessingError(event.data.code, event.data.message));
      else {
        const { bytes: output, report } = event.data;
        if (
          report.originalBytes !== file.size ||
          report.outputBytes !== output.byteLength ||
          report.outputBytes > file.size ||
          !report.completed
        ) {
          fail(
            new PdfProcessingError(
              "failed",
              "PDF worker returned inconsistent sizes",
            ),
          );
          return;
        }
        const result = new Blob([output], { type: "application/pdf" });
        cleanup();
        options.onProgress?.(1);
        resolve({
          file: report.outputBytes === file.size ? file : result,
          report,
        });
      }
    };
    worker.postMessage(
      { bytes: bytes.buffer, optimizeImages: options.optimizeImages === true },
      [bytes.buffer],
    );
    if (options.signal?.aborted) abort();
  });
}
