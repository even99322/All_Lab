// @vitest-environment node
import { describe, expect, it } from "vitest";
import { strFromU8, strToU8, unzipSync, zipSync } from "fflate";
import {
  DraftPackageError,
  exportDraftPackage,
  importDraftPackage,
} from "./backup";
import { hashPdf } from "./repository";
import type { ThesisDraft } from "./types";

async function fixture(): Promise<ThesisDraft> {
  const file = new Blob(["%PDF-1.7\nPortable reference thesis\n%%EOF"], {
    type: "application/pdf",
  });
  return {
    id: "original",
    degree: "doctorate",
    title: "非厄米微波系統",
    author: "王小明",
    date: "2026",
    notes: "保留備註與原始文字 <script>ordinary text</script>",
    file,
    fileName: "論文.pdf",
    originalName: "論文.pdf",
    originalBytes: file.size,
    storedBytes: file.size,
    sha256: await hashPdf(file),
    pageCount: 1,
    titleSource: "cover",
    compression: null,
    createdAt: "2026-10-16T01:00:00.000Z",
    updatedAt: "2026-10-16T01:00:00.000Z",
    storageStatus: "local-pending",
  };
}

async function changeManifest(
  packageFile: Blob,
  change: (manifest: Record<string, unknown>) => void,
): Promise<Blob> {
  const entries = unzipSync(new Uint8Array(await packageFile.arrayBuffer()));
  const manifest = JSON.parse(strFromU8(entries["manifest.json"]!)) as Record<
    string,
    unknown
  >;
  change(manifest);
  return new Blob([
    new Uint8Array(
      zipSync({
        "manifest.json": [strToU8(JSON.stringify(manifest)), { level: 0 }],
        "document.pdf": [entries["document.pdf"]!, { level: 0 }],
      }),
    ),
  ]);
}

describe("portable local draft ZIP", () => {
  it("round-trips one real record's PDF bytes and metadata with a new local ID", async () => {
    const original = await fixture();
    const backup = await exportDraftPackage(original);
    const restored = await importDraftPackage(backup);
    expect(restored.id).not.toBe(original.id);
    expect(restored).toMatchObject({
      title: original.title,
      author: original.author,
      date: original.date,
      notes: original.notes,
      sha256: original.sha256,
    });
    expect(await restored.file.text()).toBe(await original.file.text());
    expect(restored.storageStatus).toBe("local-pending");
  });

  it("rejects damaged bytes before importing a record", async () => {
    const bytes = new Uint8Array(
      await (await exportDraftPackage(await fixture())).arrayBuffer(),
    );
    const needle = new TextEncoder().encode("Portable reference thesis");
    const location = bytes.findIndex((_, index) =>
      needle.every((byte, position) => bytes[index + position] === byte),
    );
    expect(location).toBeGreaterThan(0);
    bytes[location] = 0;
    await expect(importDraftPackage(new Blob([bytes]))).rejects.toThrow(
      DraftPackageError,
    );
  });

  it("rejects a mismatched PDF digest even in a structurally valid ZIP", async () => {
    const backup = await exportDraftPackage(await fixture());
    const changed = await changeManifest(backup, (manifest) => {
      (manifest.record as Record<string, unknown>).sha256 = "0".repeat(64);
    });
    await expect(importDraftPackage(changed)).rejects.toMatchObject({
      code: "integrity",
    });
  });

  it.each(["degree", "date", "title"])(
    "revalidates untrusted metadata field %s",
    async (field) => {
      const backup = await exportDraftPackage(await fixture());
      const changed = await changeManifest(backup, (manifest) => {
        (manifest.record as Record<string, unknown>)[field] =
          field === "date" ? "2026-02-31" : "";
      });
      await expect(importDraftPackage(changed)).rejects.toMatchObject({
        code: "validation",
      });
    },
  );

  it("does not import external configuration or a fabricated published link", async () => {
    const backup = await exportDraftPackage(await fixture());
    const changed = await changeManifest(backup, (manifest) => {
      (manifest.record as Record<string, unknown>).downloadUrl =
        "https://untrusted.invalid/file.pdf";
    });
    await expect(importDraftPackage(changed)).rejects.toThrow(
      DraftPackageError,
    );
  });

  it("rejects path traversal and compressed entries before extraction", async () => {
    const traversal = zipSync({
      "../document.pdf": [strToU8("%PDF-1.7\n"), { level: 0 }],
      "manifest.json": [strToU8("{}"), { level: 0 }],
    });
    await expect(
      importDraftPackage(new Blob([new Uint8Array(traversal)])),
    ).rejects.toThrow(DraftPackageError);
    const bomb = zipSync({
      "document.pdf": [new Uint8Array(1_000_000), { level: 9 }],
      "manifest.json": [strToU8("{}"), { level: 0 }],
    });
    await expect(
      importDraftPackage(new Blob([new Uint8Array(bomb)])),
    ).rejects.toThrow(DraftPackageError);
  });

  it("rejects an oversized manifest and unsupported package versions", async () => {
    const large = zipSync({
      "document.pdf": [strToU8("%PDF-1.7\n"), { level: 0 }],
      "manifest.json": [new Uint8Array(65_537), { level: 0 }],
    });
    await expect(
      importDraftPackage(new Blob([new Uint8Array(large)])),
    ).rejects.toThrow(DraftPackageError);
    const changed = await changeManifest(
      await exportDraftPackage(await fixture()),
      (manifest) => {
        manifest.version = 999;
      },
    );
    await expect(importDraftPackage(changed)).rejects.toThrow(
      DraftPackageError,
    );
  });
});
