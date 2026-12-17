// @vitest-environment node
import { beforeAll, expect, it, vi } from "vitest";
import { unzlibSync, zlibSync } from "fflate";
import {
  PDFDocument,
  PDFName,
  PDFRawStream,
  PDFString,
  StandardFonts,
  rgb,
} from "pdf-lib";
import { inspectPdf, compressPdf } from "./pdf";
import { optimizePdfBytes } from "./pdf/compression";
import { coverTitleCandidates, usefulMetadataTitle } from "./pdf/title";

beforeAll(async () => {
  // The optional native canvas supplied by PDF.js is used only by this Node test.
  const canvas = await import("@napi-rs/canvas");
  vi.stubGlobal("DOMMatrix", canvas.DOMMatrix);
  vi.stubGlobal("ImageData", canvas.ImageData);
  vi.stubGlobal("Path2D", canvas.Path2D);
  vi.stubGlobal(
    "pdfjsWorker",
    await import("pdfjs-dist/legacy/build/pdf.worker.mjs"),
  );
});

async function fixture() {
  const document = await PDFDocument.create();
  document.setTitle("Transmission in Coupled Microwave Systems");
  const page = document.addPage([595, 842]);
  const font = await document.embedFont(StandardFonts.Helvetica);
  page.drawText("Transmission in Coupled Microwave Systems", {
    x: 35,
    y: 690,
    size: 23,
    font,
  });
  page.drawText("Author Example", { x: 35, y: 610, size: 12, font });
  page.drawText("E = h f; S21 = transmission", {
    x: 35,
    y: 550,
    size: 14,
    font,
  });
  page.drawLine({
    start: { x: 35, y: 500 },
    end: { x: 300, y: 470 },
    thickness: 2,
    color: rgb(0.1, 0.4, 0.7),
  });
  // An intentionally inefficient but valid Flate RGB image tests actual byte savings.
  const pixels = new Uint8Array(256 * 128 * 3);
  for (let i = 0; i < pixels.length; i++) pixels[i] = Math.floor(i / 256) % 255;
  const image = document.context.stream(zlibSync(pixels, { level: 0 }), {
    Type: "XObject",
    Subtype: "Image",
    Width: 256,
    Height: 128,
    ColorSpace: "DeviceRGB",
    BitsPerComponent: 8,
    Filter: "FlateDecode",
  });
  const imageReference = document.context.register(image);
  page.node.setXObject(PDFName.of("Figure"), imageReference);
  const content = document.context.flateStream(
    "q 256 0 0 128 35 300 cm /Figure Do Q",
  );
  page.node.addContentStream(document.context.register(content));
  const field = document.getForm().createTextField("notes");
  field.setText("Keep this annotation");
  field.addToPage(page, { x: 35, y: 230, width: 250, height: 25 });
  const outline = document.context.obj({ Type: "Outlines", Count: 1 });
  const outlineRef = document.context.register(outline);
  const item = document.context.obj({
    Title: PDFString.of("Chapter One"),
    Parent: outlineRef,
    Dest: [page.ref, PDFName.of("Fit")],
  });
  const itemRef = document.context.register(item);
  outline.set(PDFName.of("First"), itemRef);
  outline.set(PDFName.of("Last"), itemRef);
  document.catalog.set(PDFName.of("Outlines"), outlineRef);
  return { bytes: await document.save({ useObjectStreams: false }), pixels };
}

it("losslessly reduces real image streams and preserves pages, vectors, forms, fonts and outlines", async () => {
  const { bytes, pixels } = await fixture();
  const progress: number[] = [];
  const result = await optimizePdfBytes(bytes, {
    onProgress: (value) => progress.push(value),
  });
  expect(result.report.completed).toBe(true);
  expect(result.bytes.length).toBeLessThan(bytes.length / 2);
  expect(result.report.outputBytes).toBe(result.bytes.length);
  expect(result.report.imagesOptimized).toBe(1);
  const loaded = await PDFDocument.load(result.bytes);
  expect(loaded.getPageCount()).toBe(1);
  expect(loaded.getForm().getTextField("notes").getText()).toBe(
    "Keep this annotation",
  );
  expect(loaded.catalog.has(PDFName.of("Outlines"))).toBe(true);
  const images = loaded.context
    .enumerateIndirectObjects()
    .map(([, value]) => value)
    .filter(
      (value): value is PDFRawStream =>
        value instanceof PDFRawStream &&
        value.dict.lookup(PDFName.of("Subtype")) === PDFName.of("Image"),
    );
  expect(images).toHaveLength(1);
  expect(unzlibSync(images[0]!.contents)).toEqual(pixels);
  const inspectedBefore = await inspectPdf(new Blob([bytes.slice().buffer]));
  const inspectedAfter = await inspectPdf(
    new Blob([result.bytes.slice().buffer]),
  );
  expect(inspectedBefore.titleCandidates[0]).toBe(
    "Transmission in Coupled Microwave Systems",
  );
  expect(inspectedAfter.titleCandidates).toEqual(
    inspectedBefore.titleCandidates,
  );
  expect(inspectedAfter.pageCount).toBe(inspectedBefore.pageCount);
  expect(
    progress.every(
      (value, index) => index === 0 || value >= progress[index - 1]!,
    ),
  ).toBe(true);
});

it("retains the original when another honest optimization yields no savings", async () => {
  const { bytes } = await fixture();
  const first = await optimizePdfBytes(bytes);
  const second = await optimizePdfBytes(first.bytes);
  expect(second.report.completed).toBe(true);
  expect(second.bytes.length).toBeLessThanOrEqual(first.bytes.length);
  expect(second.report.imagesOptimized).toBe(0);
  expect(second.report.outputBytes).toBe(second.bytes.length);
});

it("rejects invalid documents, signed rewrites and cancelled jobs with specific codes", async () => {
  await expect(inspectPdf(new Blob(["ordinary text"]))).rejects.toMatchObject({
    code: "invalid",
  });
  await expect(
    optimizePdfBytes(new TextEncoder().encode("%PDF-1.7 invalid")),
  ).rejects.toMatchObject({ code: "invalid" });
  const { bytes } = await fixture();
  const document = await PDFDocument.load(bytes);
  document.catalog.set(
    PDFName.of("SignedFixture"),
    document.context.obj({
      Type: "Sig",
      ByteRange: [0, 1, 2, 3],
      Contents: PDFString.of("signature"),
    }),
  );
  await expect(optimizePdfBytes(await document.save())).rejects.toMatchObject({
    code: "signed",
  });
  const controller = new AbortController();
  controller.abort();
  await expect(
    inspectPdf(new Blob([bytes.slice().buffer]), { signal: controller.signal }),
  ).rejects.toMatchObject({ code: "cancelled" });
  await expect(
    optimizePdfBytes(bytes, { signal: controller.signal }),
  ).rejects.toMatchObject({ code: "cancelled" });
  await expect(
    compressPdf(new Blob([bytes.slice().buffer])),
  ).rejects.toMatchObject({ code: "unsupported" });
});

it("leaves scanned covers and generic metadata for manual entry", async () => {
  const document = await PDFDocument.create();
  document.addPage();
  document.setTitle("Microsoft Word - final-thesis.docx");
  const result = await inspectPdf(
    new Blob([(await document.save()).slice().buffer]),
  );
  expect(result).toMatchObject({
    hasText: false,
    titleCandidates: [],
    titleSource: "none",
    pageCount: 1,
  });
  document.setTitle("Coupled Magnonic Microwave Modes");
  expect(
    await inspectPdf(new Blob([(await document.save()).slice().buffer])),
  ).toMatchObject({
    titleCandidates: ["Coupled Magnonic Microwave Modes"],
    titleSource: "metadata",
  });
});

it("selects Chinese and English cover titles without inferring author or date", () => {
  const item = (str: string, y: number, size: number) => ({
    str,
    transform: [size, 0, 0, size, 30, y],
    height: size,
  });
  const candidates = coverTitleCandidates([
    item("國立中正大學", 800, 28),
    item("博士論文", 740, 22),
    item("非厄米磁振系統之", 650, 24),
    item("微波傳輸與耦合研究", 615, 24),
    item("研究生：王小明", 510, 14),
    item("中華民國一一五年", 400, 14),
  ]);
  expect(candidates[0]).toBe("非厄米磁振系統之微波傳輸與耦合研究");
  expect(candidates.join(" ")).not.toMatch(/王小明|中正大學|博士論文/);
  expect(usefulMetadataTitle("Untitled")).toBeNull();
  expect(usefulMetadataTitle("Quantum Microwave Systems")).toBe(
    "Quantum Microwave Systems",
  );
});

it("does not expand a deliberately excessive compressed stream beyond its budget", async () => {
  const document = await PDFDocument.create();
  document.addPage();
  const bytes = new Uint8Array(33_000_000);
  // A valid zlib stream larger than the output budget must be skipped safely.
  const bad = document.context.stream(zlibSync(bytes), {
    Filter: "FlateDecode",
  });
  document.catalog.set(
    PDFName.of("UnreferencedDecoderFixture"),
    document.context.register(bad),
  );
  const source = await document.save();
  const result = await optimizePdfBytes(source);
  expect(result.report.completed).toBe(true);
  expect(result.bytes.length).toBeLessThanOrEqual(source.length);
});
