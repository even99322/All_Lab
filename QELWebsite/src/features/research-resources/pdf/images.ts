import { PDFName, PDFNumber, PDFRawStream } from "pdf-lib";

const MAX_IMAGE_PIXELS = 20_000_000;
const MAX_IMAGE_EDGE = 2400;

function jpegFrame(
  bytes: Uint8Array,
): { width: number; height: number } | null {
  if (bytes[0] !== 0xff || bytes[1] !== 0xd8) return null;
  let offset = 2;
  for (
    let count = 0;
    count < 2048 && offset < Math.min(bytes.length, 1_000_000);
    count++
  ) {
    if (bytes[offset++] !== 0xff) return null;
    while (bytes[offset] === 0xff) offset++;
    const marker = bytes[offset++];
    if (marker === undefined || marker === 0xda || marker === 0xd9) return null;
    if (marker === 0x01 || (marker >= 0xd0 && marker <= 0xd8)) continue;
    const length = (bytes[offset] ?? 0) * 256 + (bytes[offset + 1] ?? 0);
    if (length < 2 || offset + length > bytes.length) return null;
    if (
      marker >= 0xc0 &&
      marker <= 0xcf &&
      ![0xc4, 0xc8, 0xcc].includes(marker)
    ) {
      if (
        length < 8 ||
        bytes[offset + 2] !== 8 ||
        ![1, 3].includes(bytes[offset + 7] ?? 0)
      )
        return null;
      return {
        width: (bytes[offset + 5] ?? 0) * 256 + (bytes[offset + 6] ?? 0),
        height: (bytes[offset + 3] ?? 0) * 256 + (bytes[offset + 4] ?? 0),
      };
    }
    offset += length;
  }
  return null;
}

/** Only plain JPEG photos are eligible. Scientific vectors are never rasterized. */
export async function optimizeJpegImage(
  image: PDFRawStream,
  pixelBudget: number,
): Promise<{
  bytes: Uint8Array;
  width: number;
  height: number;
  pixels: number;
} | null> {
  if (
    typeof OffscreenCanvas === "undefined" ||
    typeof createImageBitmap === "undefined"
  )
    return null;
  // Check the JPEG's own dimensions before invoking a browser decoder, not afterwards.
  const frame = jpegFrame(image.contents);
  const { dict } = image;
  if (
    dict.lookup(PDFName.of("Subtype")) !== PDFName.of("Image") ||
    dict.lookup(PDFName.of("Filter")) !== PDFName.of("DCTDecode") ||
    ![PDFName.of("DeviceRGB"), PDFName.of("DeviceGray")].includes(
      dict.lookup(PDFName.of("ColorSpace")) as PDFName,
    ) ||
    (
      dict.lookup(PDFName.of("BitsPerComponent")) as PDFNumber | undefined
    )?.asNumber() !== 8 ||
    [
      "Mask",
      "SMask",
      "ImageMask",
      "Decode",
      "DecodeParms",
      "Alternates",
      "OPI",
    ].some((key) => dict.has(PDFName.of(key)))
  )
    return null;
  const width = (
    dict.lookup(PDFName.of("Width")) as PDFNumber | undefined
  )?.asNumber();
  const height = (
    dict.lookup(PDFName.of("Height")) as PDFNumber | undefined
  )?.asNumber();
  if (!frame || frame.width !== width || frame.height !== height) return null;
  if (
    !width ||
    !height ||
    !Number.isInteger(width) ||
    !Number.isInteger(height) ||
    width * height > Math.min(MAX_IMAGE_PIXELS, pixelBudget)
  )
    return null;
  let bitmap: ImageBitmap | undefined;
  let canvas: OffscreenCanvas | undefined;
  try {
    // Orientation, alpha and colour transforms are explicit; uncommon PDF encodings are skipped.
    bitmap = await createImageBitmap(
      new Blob([image.contents.slice().buffer], { type: "image/jpeg" }),
      {
        imageOrientation: "none",
        premultiplyAlpha: "none",
        colorSpaceConversion: "none",
      },
    );
    if (bitmap.width !== width || bitmap.height !== height) return null;
    const scale = Math.min(1, MAX_IMAGE_EDGE / Math.max(width, height));
    const outputWidth = Math.max(1, Math.round(width * scale));
    const outputHeight = Math.max(1, Math.round(height * scale));
    canvas = new OffscreenCanvas(outputWidth, outputHeight);
    const context = canvas.getContext("2d", { alpha: false });
    if (!context) return null;
    context.imageSmoothingEnabled = true;
    context.imageSmoothingQuality = "high";
    context.drawImage(bitmap, 0, 0, outputWidth, outputHeight);
    const compressed = await canvas.convertToBlob({
      type: "image/jpeg",
      quality: 0.85,
    });
    if (
      compressed.type !== "image/jpeg" ||
      compressed.size >= image.contents.length
    )
      return null;
    return {
      bytes: new Uint8Array(await compressed.arrayBuffer()),
      width: outputWidth,
      height: outputHeight,
      pixels: width * height,
    };
  } catch {
    return null;
  } finally {
    bitmap?.close();
    if (canvas) {
      canvas.width = 0;
      canvas.height = 0;
    }
  }
}
