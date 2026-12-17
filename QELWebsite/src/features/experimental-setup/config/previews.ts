/** Separate renders of the same meshes; no recoloring of instrument/portrait pixels. */
export function setupPreview(name: string, appearance: "light" | "dark") {
  return `/setup-previews/${appearance === "light" ? "light/" : ""}${name}.jpg`;
}
