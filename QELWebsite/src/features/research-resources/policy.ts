import type { ThesisDegree } from "./types";

/** All limits use decimal MB: 1 MB = 1,000,000 bytes. */
export const MB = 1_000_000;
/** Current processing guard; a higher doctoral original-file limit is not yet agreed. */
export const MAX_LOCAL_BYTES = 100 * MB;
export const DEGREE_POLICY: Record<
  ThesisDegree,
  { directBytes: number; compressedBytes: number | null }
> = {
  undergraduate: { directBytes: 30 * MB, compressedBytes: 35 * MB },
  master: { directBytes: 50 * MB, compressedBytes: 55 * MB },
  doctorate: { directBytes: 100 * MB, compressedBytes: null },
};

export type UploadDecision = {
  allowed: boolean;
  needsCompression: boolean;
  reason:
    | "direct"
    | "compression-required"
    | "compressed"
    | "external-required"
    | "compressed-too-large"
    | "invalid-size";
};

export function evaluateUpload(
  degree: ThesisDegree,
  originalBytes: number,
  outputBytes: number,
  compressionCompleted: boolean,
): UploadDecision {
  if (
    !Object.hasOwn(DEGREE_POLICY, degree) ||
    !Number.isSafeInteger(originalBytes) ||
    originalBytes <= 0 ||
    !Number.isSafeInteger(outputBytes) ||
    outputBytes <= 0
  ) {
    return { allowed: false, needsCompression: false, reason: "invalid-size" };
  }
  if (originalBytes > MAX_LOCAL_BYTES) {
    return {
      allowed: false,
      needsCompression: false,
      reason: "external-required",
    };
  }
  const policy = DEGREE_POLICY[degree];
  if (
    originalBytes <= policy.directBytes &&
    outputBytes <= policy.directBytes
  ) {
    return { allowed: true, needsCompression: false, reason: "direct" };
  }
  if (!compressionCompleted) {
    return {
      allowed: false,
      needsCompression: true,
      reason: "compression-required",
    };
  }
  if (policy.compressedBytes !== null && outputBytes > policy.compressedBytes) {
    return {
      allowed: false,
      needsCompression: true,
      reason: "compressed-too-large",
    };
  }
  return { allowed: true, needsCompression: true, reason: "compressed" };
}
