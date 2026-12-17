import { strFromU8, strToU8, unzipSync, zipSync } from "fflate";
import { MAX_LOCAL_BYTES } from "./policy";
import { validateDraft } from "./repository";
import type { ThesisDraft } from "./types";
import { privateSharing, sharingOf } from "./sharing";

const FORMAT = "qel-thesis-draft";
const MANIFEST_LIMIT = 64 * 1024;
const PACKAGE_LIMIT = MAX_LOCAL_BYTES + 128 * 1024;
const PDF_ENTRY = "document.pdf";
const MANIFEST_ENTRY = "manifest.json";

export class DraftPackageError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "DraftPackageError";
  }
}

function fail(message: string): never {
  throw new DraftPackageError(message);
}

const crcTable = Uint32Array.from({ length: 256 }, (_, value) => {
  let crc = value;
  for (let bit = 0; bit < 8; bit += 1) {
    crc = crc & 1 ? 0xedb88320 ^ (crc >>> 1) : crc >>> 1;
  }
  return crc >>> 0;
});

function crc32(data: Uint8Array): number {
  let crc = 0xffffffff;
  for (const byte of data) {
    crc = (crcTable[(crc ^ byte) & 0xff] ?? 0) ^ (crc >>> 8);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

/**
 * Our portable format intentionally stores both entries without ZIP compression.
 * PDF already contains compressed streams. Requiring stored, bounded entries
 * prevents decompression bombs before fflate sees any untrusted entry.
 */
function validateZip(bytes: Uint8Array): void {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  if (bytes.length < 22 || view.getUint32(0, true) !== 0x04034b50) {
    fail("This is not a QEL draft ZIP package.");
  }
  const end = bytes.length - 22;
  if (
    view.getUint32(end, true) !== 0x06054b50 ||
    view.getUint16(end + 4, true) !== 0 ||
    view.getUint16(end + 6, true) !== 0 ||
    view.getUint16(end + 8, true) !== 2 ||
    view.getUint16(end + 10, true) !== 2 ||
    view.getUint16(end + 20, true) !== 0
  ) {
    fail("Unsupported, truncated or multi-volume ZIP package.");
  }
  const directorySize = view.getUint32(end + 12, true);
  const directoryOffset = view.getUint32(end + 16, true);
  if (directoryOffset + directorySize !== end) fail("Invalid ZIP directory.");
  const names = new Set<string>();
  const ranges: [number, number][] = [];
  let offset = directoryOffset;
  for (let index = 0; index < 2; index += 1) {
    if (offset + 46 > end || view.getUint32(offset, true) !== 0x02014b50) {
      fail("Invalid ZIP entry.");
    }
    const flags = view.getUint16(offset + 8, true);
    const method = view.getUint16(offset + 10, true);
    const expectedCrc = view.getUint32(offset + 16, true);
    const compressed = view.getUint32(offset + 20, true);
    const expanded = view.getUint32(offset + 24, true);
    const nameLength = view.getUint16(offset + 28, true);
    const extraLength = view.getUint16(offset + 30, true);
    const commentLength = view.getUint16(offset + 32, true);
    const localOffset = view.getUint32(offset + 42, true);
    const next = offset + 46 + nameLength + extraLength + commentLength;
    if (next > end || nameLength > 64) fail("Invalid ZIP entry name.");
    const name = strFromU8(
      bytes.subarray(offset + 46, offset + 46 + nameLength),
    );
    if (
      ![PDF_ENTRY, MANIFEST_ENTRY].includes(name) ||
      names.has(name) ||
      (flags & ~0x0800) !== 0 ||
      method !== 0 ||
      compressed !== expanded ||
      expanded <= 0 ||
      expanded > (name === MANIFEST_ENTRY ? MANIFEST_LIMIT : MAX_LOCAL_BYTES)
    ) {
      fail("Unexpected, compressed, oversized or duplicate ZIP entry.");
    }
    if (
      localOffset + 30 > directoryOffset ||
      view.getUint32(localOffset, true) !== 0x04034b50 ||
      view.getUint16(localOffset + 6, true) !== flags ||
      view.getUint16(localOffset + 8, true) !== method ||
      view.getUint32(localOffset + 14, true) !== expectedCrc ||
      view.getUint32(localOffset + 18, true) !== compressed ||
      view.getUint32(localOffset + 22, true) !== expanded
    ) {
      fail("ZIP entry headers do not match.");
    }
    const localNameLength = view.getUint16(localOffset + 26, true);
    const localExtraLength = view.getUint16(localOffset + 28, true);
    const dataOffset = localOffset + 30 + localNameLength + localExtraLength;
    if (
      localNameLength !== nameLength ||
      dataOffset + expanded > directoryOffset ||
      strFromU8(
        bytes.subarray(localOffset + 30, localOffset + 30 + localNameLength),
      ) !== name
    ) {
      fail("Invalid ZIP local entry.");
    }
    if (
      crc32(bytes.subarray(dataOffset, dataOffset + expanded)) !== expectedCrc
    ) {
      fail("The ZIP package is damaged (checksum mismatch).");
    }
    ranges.push([localOffset, dataOffset + expanded]);
    names.add(name);
    offset = next;
  }
  ranges.sort((a, b) => a[0] - b[0]);
  if (
    offset !== end ||
    ranges[0]?.[0] !== 0 ||
    ranges[0]?.[1] !== ranges[1]?.[0] ||
    ranges[1]?.[1] !== directoryOffset
  ) {
    fail("ZIP entries overlap or contain unexpected data.");
  }
}

const recordKeys = [
  "id",
  "degree",
  "title",
  "author",
  "date",
  "notes",
  "fileName",
  "originalName",
  "originalBytes",
  "storedBytes",
  "sha256",
  "pageCount",
  "titleSource",
  "compression",
  "createdAt",
  "updatedAt",
  "storageStatus",
] as const;

export async function exportDraftPackage(draft: ThesisDraft): Promise<Blob> {
  await validateDraft(draft);
  const record: Record<string, unknown> = Object.fromEntries(
    recordKeys.map((key) => [key, draft[key]]),
  );
  record.sharing = sharingOf(draft);
  record.publicationId = draft.publicationId ?? draft.id;
  const manifest = strToU8(
    JSON.stringify({ format: FORMAT, version: 2, record }),
  );
  if (manifest.byteLength > MANIFEST_LIMIT)
    fail("Draft metadata is too large.");
  const pdf = new Uint8Array(await draft.file.arrayBuffer());
  const bytes = zipSync({
    [MANIFEST_ENTRY]: [manifest, { level: 0 }],
    [PDF_ENTRY]: [pdf, { level: 0 }],
  });
  return new Blob([new Uint8Array(bytes)], { type: "application/zip" });
}

export async function importDraftPackage(file: Blob): Promise<ThesisDraft> {
  if (!file || file.size <= 0 || file.size > PACKAGE_LIMIT) {
    fail("The draft ZIP exceeds the 100 MB PDF processing limit.");
  }
  const bytes = new Uint8Array(await file.arrayBuffer());
  validateZip(bytes);
  const entries = unzipSync(bytes);
  const manifestBytes = entries[MANIFEST_ENTRY];
  const pdfBytes = entries[PDF_ENTRY];
  if (!manifestBytes || !pdfBytes)
    fail("The draft ZIP is missing required files.");
  let manifest: unknown;
  try {
    manifest = JSON.parse(strFromU8(manifestBytes));
  } catch {
    fail("The draft manifest is not valid JSON.");
  }
  if (!manifest || typeof manifest !== "object" || Array.isArray(manifest)) {
    fail("Invalid draft manifest.");
  }
  const parsed = manifest as Record<string, unknown>;
  if (
    parsed.format !== FORMAT ||
    ![1, 2].includes(parsed.version as number) ||
    Object.keys(parsed).some(
      (key) => !["format", "version", "record"].includes(key),
    ) ||
    !parsed.record ||
    typeof parsed.record !== "object" ||
    Array.isArray(parsed.record)
  ) {
    fail("Unsupported draft manifest version or format.");
  }
  const record = parsed.record as Record<string, unknown>;
  const expectedKeys: readonly string[] =
    parsed.version === 2
      ? [...recordKeys, "sharing", "publicationId"]
      : recordKeys;
  if (
    Object.keys(record).length !== expectedKeys.length ||
    Object.keys(record).some((key) => !expectedKeys.includes(key))
  ) {
    fail("The draft manifest contains unexpected fields.");
  }
  const draft = {
    ...record,
    sharing: parsed.version === 1 ? privateSharing() : record.sharing,
    publicationId: parsed.version === 1 ? record.id : record.publicationId,
    file: new Blob([new Uint8Array(pdfBytes)], { type: "application/pdf" }),
  } as ThesisDraft;
  await validateDraft(draft);
  // Local identity changes; the consent and stable publication identity stay in the backup.
  // Restoring does not publish anything; only an approved registry is public.
  return { ...draft, id: crypto.randomUUID() };
}
