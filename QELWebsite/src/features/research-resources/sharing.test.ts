// @vitest-environment node
import { beforeEach, describe, expect, it } from "vitest";
import { IDBFactory } from "fake-indexeddb";
import { strFromU8, strToU8, unzipSync, zipSync } from "fflate";
import { exportDraftPackage, importDraftPackage } from "./backup";
import { hashPdf, listDrafts, saveDraft, validateMetadata } from "./repository";
import { privateSharing, publicationRequest, sharingOf } from "./sharing";
import type { ThesisDraft } from "./types";

async function fixture(): Promise<ThesisDraft> {
  const file = new Blob(["%PDF-1.7\nconsent test\n%%EOF"], {
    type: "application/pdf",
  });
  return {
    id: "consent-test",
    degree: "undergraduate",
    title: "Public title",
    author: "Author",
    date: "2026",
    notes: "PRIVATE NOTE",
    file,
    fileName: "PRIVATE-file.pdf",
    originalName: "PRIVATE-file.pdf",
    originalBytes: file.size,
    storedBytes: file.size,
    sha256: await hashPdf(file),
    pageCount: 1,
    titleSource: "manual",
    compression: null,
    createdAt: "2026-10-16T01:00:00.000Z",
    updatedAt: "2026-10-16T01:00:00.000Z",
    storageStatus: "local-pending",
  };
}
beforeEach(() => {
  globalThis.indexedDB = new IDBFactory();
});
describe("author publication preference", () => {
  it("treats legacy saved drafts as private and persists explicit opt-in then opt-out", async () => {
    const draft = await fixture();
    await saveDraft(draft);
    expect((await listDrafts())[0]?.sharing).toEqual(privateSharing());
    const publicDraft: ThesisDraft = {
      ...draft,
      sharing: {
        visibility: "bibliography",
        consentedAt: "2026-10-16T01:00:00.000Z",
      },
    };
    await saveDraft(publicDraft);
    expect((await listDrafts())[0]?.sharing?.visibility).toBe("bibliography");
    await saveDraft({ ...publicDraft, sharing: privateSharing() });
    expect((await listDrafts())[0]?.sharing?.visibility).toBe("private");
  });
  it("requires valid consent and never exposes private payload fields in a publication request", async () => {
    const draft = await fixture();
    expect(() =>
      validateMetadata({
        ...draft,
        sharing: { visibility: "bibliography", consentedAt: null },
      }),
    ).toThrow();
    expect(publicationRequest(draft)).toMatchObject({
      action: "withdraw",
      id: draft.id,
    });
    const publicDraft: ThesisDraft = {
      ...draft,
      sharing: {
        visibility: "bibliography",
        consentedAt: "2026-10-16T01:00:00.000Z",
      },
    };
    const request = publicationRequest(publicDraft);
    expect(request.action).toBe("publish");
    expect(JSON.stringify(request)).not.toMatch(
      /PRIVATE|sha256|originalName|fileName|storedBytes|notes/,
    );
  });
  it("requires independent PDF consent and binds only the explicitly allowed document", async () => {
    const draft = await fixture();
    const sharing = {
      visibility: "bibliography" as const,
      consentedAt: "2026-10-16T01:00:00.000Z",
    };
    expect(publicationRequest({ ...draft, sharing }).pdfPermission).toEqual({
      allowed: false,
      consentedAt: null,
      documentSha256: null,
    });
    expect(() =>
      validateMetadata({
        ...draft,
        sharing: {
          ...sharing,
          pdfConsent: { allowed: true, consentedAt: null },
        },
      }),
    ).toThrow();
    expect(() =>
      validateMetadata({
        ...draft,
        sharing: {
          ...privateSharing(),
          pdfConsent: { allowed: true, consentedAt: sharing.consentedAt },
        },
      }),
    ).toThrow();
    const allowed = {
      ...draft,
      sharing: {
        ...sharing,
        pdfConsent: { allowed: true, consentedAt: sharing.consentedAt },
      },
    };
    const restored = await importDraftPackage(
      await exportDraftPackage(allowed),
    );
    expect(sharingOf(restored).pdfConsent).toEqual(allowed.sharing.pdfConsent);
    expect(publicationRequest(restored).pdfPermission).toEqual({
      allowed: true,
      consentedAt: sharing.consentedAt,
      documentSha256: draft.sha256,
    });
    expect(
      publicationRequest({ ...restored, sharing: privateSharing() })
        .pdfPermission.allowed,
    ).toBe(false);
  });
  it("round-trips consent and stable publication identity, while v1 backups remain private", async () => {
    const original: ThesisDraft = {
      ...(await fixture()),
      publicationId: "stable-publication",
      sharing: {
        visibility: "bibliography",
        consentedAt: "2026-10-16T01:00:00.000Z",
      },
    };
    const backup = await exportDraftPackage(original);
    const restored = await importDraftPackage(backup);
    expect(restored.id).not.toBe(original.id);
    expect(restored.publicationId).toBe(original.publicationId);
    expect(sharingOf(restored)).toEqual(original.sharing);
    const request = publicationRequest(restored);
    expect(request.action === "publish" && request.record.id).toBe(
      "stable-publication",
    );
    const entries = unzipSync(new Uint8Array(await backup.arrayBuffer()));
    const manifest = JSON.parse(strFromU8(entries["manifest.json"]!));
    manifest.version = 1;
    delete manifest.record.sharing;
    delete manifest.record.publicationId;
    const legacy = new Blob([
      new Uint8Array(
        zipSync({
          "manifest.json": [strToU8(JSON.stringify(manifest)), { level: 0 }],
          "document.pdf": [entries["document.pdf"]!, { level: 0 }],
        }),
      ),
    ]);
    expect(sharingOf(await importDraftPackage(legacy))).toEqual(
      privateSharing(),
    );
  });
});
