import { Unzlib, zlibSync } from "fflate";
import {
  PDFArray,
  PDFDict,
  PDFDocument,
  PDFName,
  PDFNumber,
  PDFRawStream,
  PDFRef,
} from "pdf-lib";
import type { CompressionReport, PdfJobOptions } from "../types";
import {
  asPdfError,
  checkPdfHeader,
  checkPdfJob,
  PdfProcessingError,
} from "./errors";
import { optimizeJpegImage } from "./images";

const MAX_STREAM_BYTES = 32_000_000;
const MAX_INFLATED_BYTES = 160_000_000;

/** Inflate with an explicit output budget. Predictors and image pixels remain untouched. */
function inflateBounded(bytes: Uint8Array, limit: number): Uint8Array | null {
  const parts: Uint8Array[] = [];
  let length = 0;
  try {
    const stream = new Unzlib((chunk) => {
      length += chunk.length;
      if (length > limit) throw new Error("stream-budget");
      parts.push(chunk);
    });
    for (let offset = 0; offset < bytes.length; offset += 4096) {
      stream.push(
        bytes.subarray(offset, offset + 4096),
        offset + 4096 >= bytes.length,
      );
    }
  } catch {
    return null;
  }
  const result = new Uint8Array(length);
  let offset = 0;
  for (const part of parts) {
    result.set(part, offset);
    offset += part.length;
  }
  return result;
}

function hasSignature(document: PDFDocument): boolean {
  const visited = new Set<unknown>();
  const visit = (value: unknown, depth: number): boolean => {
    if (depth > 40 || visited.has(value)) return false;
    visited.add(value);
    if (value instanceof PDFRef)
      return visit(document.context.lookup(value), depth + 1);
    if (value instanceof PDFArray)
      return value.asArray().some((item) => visit(item, depth + 1));
    if (!(value instanceof PDFDict)) return false;
    if (value.has(PDFName.of("ByteRange")) && value.has(PDFName.of("Contents")))
      return true;
    return value.values().some((item) => visit(item, depth + 1));
  };
  return document.context
    .enumerateIndirectObjects()
    .some(([, value]) => visit(value, 0));
}

export type OptimizedPdf = { bytes: Uint8Array; report: CompressionReport };
export type PdfCompressionOptions = PdfJobOptions & {
  optimizeImages?: boolean;
};

/**
 * Lossless by default. The entire PDF object graph is retained: pages,
 * fonts, text, formulas, vector drawings, annotations and outlines are not rebuilt.
 * JPEG re-encoding is opt-in; JPX, masks, colour profiles and predictors are retained.
 * Flate streams are re-deflated only if smaller; original encoded bytes are retained
 * when the codec, inflation budget or compression result is unsuitable.
 */
async function optimize(
  source: Uint8Array,
  options: PdfCompressionOptions = {},
): Promise<OptimizedPdf> {
  checkPdfJob(options.signal);
  checkPdfHeader(source);
  let document: PDFDocument;
  try {
    document = await PDFDocument.load(source, {
      updateMetadata: false,
      throwOnInvalidObject: true,
      capNumbers: false,
    });
  } catch (error) {
    throw asPdfError(error);
  }
  if (!document.getPageCount()) throw new PdfProcessingError("invalid");
  if (hasSignature(document)) throw new PdfProcessingError("signed");
  const objects = document.context.enumerateIndirectObjects();
  if (objects.length > 100_000)
    throw new PdfProcessingError("unsupported", "Too many PDF objects");
  let imagesOptimized = 0;
  let inflatedBytes = 0;
  let imagePixels = 0;
  for (const [index, [reference, object]] of objects.entries()) {
    checkPdfJob(options.signal);
    if (options.optimizeImages && object instanceof PDFRawStream) {
      const image = await optimizeJpegImage(object, 48_000_000 - imagePixels);
      if (image) {
        const dict = object.dict.clone(document.context);
        dict.set(PDFName.of("Width"), PDFNumber.of(image.width));
        dict.set(PDFName.of("Height"), PDFNumber.of(image.height));
        dict.set(PDFName.of("ColorSpace"), PDFName.of("DeviceRGB"));
        document.context.assign(reference, PDFRawStream.of(dict, image.bytes));
        imagesOptimized++;
        imagePixels += image.pixels;
      }
    }
    if (
      object instanceof PDFRawStream &&
      object.dict.lookup(PDFName.of("Filter")) === PDFName.of("FlateDecode")
    ) {
      const remaining = Math.min(
        MAX_STREAM_BYTES,
        MAX_INFLATED_BYTES - inflatedBytes,
      );
      const decoded =
        remaining > 0 ? inflateBounded(object.contents, remaining) : null;
      if (decoded) {
        inflatedBytes += decoded.length;
        const optimized = zlibSync(decoded, { level: 9 });
        if (optimized.length < object.contents.length) {
          document.context.assign(
            reference,
            PDFRawStream.of(object.dict.clone(document.context), optimized),
          );
          if (object.dict.lookup(PDFName.of("Subtype")) === PDFName.of("Image"))
            imagesOptimized++;
        }
      }
    }
    options.onProgress?.(
      0.08 + ((index + 1) / Math.max(1, objects.length)) * 0.72,
    );
    if (index % 12 === 0)
      await new Promise((resolve) => setTimeout(resolve, 0));
  }
  checkPdfJob(options.signal);
  const optimized = await document.save({
    useObjectStreams: true,
    updateFieldAppearances: false,
    addDefaultPage: false,
    objectsPerTick: 40,
  });
  options.onProgress?.(0.9);
  checkPdfJob(options.signal);
  // A second parse verifies the generated object graph before choosing this result.
  const roundTrip = await PDFDocument.load(optimized, {
    updateMetadata: false,
    throwOnInvalidObject: true,
  });
  if (roundTrip.getPageCount() !== document.getPageCount())
    throw new PdfProcessingError("failed", "Page count changed");
  const bytes = optimized.length < source.length ? optimized : source;
  return {
    bytes,
    report: {
      originalBytes: source.length,
      outputBytes: bytes.length,
      imagesOptimized: bytes === source ? 0 : imagesOptimized,
      method: imagesOptimized > 0 && bytes !== source ? "images" : "structure",
      completed: true,
    },
  };
}

export async function optimizePdfBytes(
  source: Uint8Array,
  options: PdfCompressionOptions = {},
): Promise<OptimizedPdf> {
  try {
    return await optimize(source, options);
  } catch (error) {
    throw asPdfError(error);
  }
}
