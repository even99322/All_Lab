/** Separate local preview, owner-authorized hosted review, and authenticated member builds. */
export function labBuildPolicy({
  command,
  mode,
  isPreview = false,
}: {
  command: "serve" | "build";
  mode: string;
  isPreview?: boolean;
}) {
  const localPreview = command === "serve" && !isPreview && mode !== "test";
  const siteReview = mode === "review";
  return {
    localPreview,
    siteReview,
    privateLab: localPreview || siteReview || mode === "private",
  };
}
