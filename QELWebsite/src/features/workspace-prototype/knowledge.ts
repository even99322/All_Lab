import type {
  Article,
  LocalFile,
  KnowledgeLocation,
  PrototypeState,
} from "./types";

export type KnowledgeArea = KnowledgeLocation["area"];
export type KnowledgeScope = { area: KnowledgeArea | ""; target: string };
export const instrumentIds = ["dc", "vna", "quantum"] as const;

// Additive v1 compatibility: reading an older record never rewrites its data.
// Original content categories remain separate from the new storage location.
export function knowledgeLocation(
  row: Pick<Article | LocalFile, "category" | "location">,
): KnowledgeLocation {
  return (
    row.location ??
    (row.category === "instruments"
      ? { area: "instruments", instrumentId: "" }
      : { area: "projects", folderId: "" })
  );
}
export function locationTarget(location: KnowledgeLocation) {
  return location.area === "instruments"
    ? location.instrumentId
    : location.folderId;
}
export function matchesKnowledge(
  row: Pick<Article | LocalFile, "category" | "location">,
  scope: KnowledgeScope,
) {
  const location = knowledgeLocation(row);
  return (
    (!scope.area || scope.area === location.area) &&
    (!scope.area ||
      !scope.target ||
      (scope.target === "unfiled"
        ? locationTarget(location) === ""
        : locationTarget(location) === scope.target))
  );
}
export function scopeLocation(
  scope: KnowledgeScope,
  state: PrototypeState,
): KnowledgeLocation {
  if (scope.area === "instruments")
    return {
      area: "instruments",
      instrumentId: instrumentIds.find((id) => id === scope.target) ?? "",
    };
  return {
    area: "projects",
    folderId: (state.knowledgeFolders ?? []).some((p) => p.id === scope.target)
      ? scope.target
      : "",
  };
}
export function knowledgeUrl(location: KnowledgeLocation) {
  return (
    "/workspace/academy?" +
    new URLSearchParams({
      area: location.area,
      target: locationTarget(location) || "unfiled",
      tab: "all",
    })
  );
}
