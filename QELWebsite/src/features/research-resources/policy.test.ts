import { describe, expect, it } from "vitest";
import { DEGREE_POLICY, evaluateUpload, MAX_LOCAL_BYTES, MB } from "./policy";

describe("degree upload policy (decimal MB)", () => {
  it("uses the approved three direct and compressed thresholds", () => {
    expect(DEGREE_POLICY).toEqual({
      undergraduate: { directBytes: 30_000_000, compressedBytes: 35_000_000 },
      master: { directBytes: 50_000_000, compressedBytes: 55_000_000 },
      doctorate: { directBytes: 100_000_000, compressedBytes: null },
    });
    expect(MAX_LOCAL_BYTES).toBe(100_000_000);
  });

  it.each(["undergraduate", "master"] as const)(
    "accepts the exact %s direct boundary and requires processing one byte above it",
    (degree) => {
      const bytes = DEGREE_POLICY[degree].directBytes;
      expect(evaluateUpload(degree, bytes, bytes, false)).toEqual({
        allowed: true,
        needsCompression: false,
        reason: "direct",
      });
      expect(evaluateUpload(degree, bytes + 1, bytes + 1, false).reason).toBe(
        "compression-required",
      );
    },
  );

  it.each(["undergraduate", "master"] as const)(
    "enforces the actual %s compressed output, including the exact boundary",
    (degree) => {
      const target = DEGREE_POLICY[degree].compressedBytes!;
      expect(evaluateUpload(degree, 60 * MB, target, true).allowed).toBe(true);
      expect(evaluateUpload(degree, 60 * MB, target + 1, true).reason).toBe(
        "compressed-too-large",
      );
      expect(evaluateUpload(degree, 60 * MB, target, false).allowed).toBe(
        false,
      );
    },
  );

  it("accepts the exact 100 MB doctoral direct boundary without requiring compression", () => {
    expect(evaluateUpload("doctorate", 100 * MB, 100 * MB, false)).toEqual({
      allowed: true,
      needsCompression: false,
      reason: "direct",
    });
  });

  it("keeps the doctoral output target unset while retaining the original-file guard", () => {
    expect(DEGREE_POLICY.doctorate.compressedBytes).toBeNull();
    expect(evaluateUpload("doctorate", 100 * MB + 1, MB, true).reason).toBe(
      "external-required",
    );
  });

  it("routes originals exceeding 100 MB externally even when output is small", () => {
    expect(evaluateUpload("master", MAX_LOCAL_BYTES + 1, MB, true).reason).toBe(
      "external-required",
    );
  });

  it.each([0, -1, NaN, Infinity, 1.1])(
    "rejects invalid byte size %s",
    (bytes) => {
      expect(evaluateUpload("undergraduate", bytes, 1, true).reason).toBe(
        "invalid-size",
      );
      expect(evaluateUpload("undergraduate", 1, bytes, true).reason).toBe(
        "invalid-size",
      );
    },
  );
});
