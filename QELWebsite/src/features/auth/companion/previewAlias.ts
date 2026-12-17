/**
 * TEMPORARY helpers for private previews (VITE_COMPANION_PREVIEW=1 or dev).
 * Claude artifact links only carry a plain "#name", never "#/path", so short
 * names are mapped onto the hash routes before the app starts.
 */
const aliases: Record<string, string> = {
  "companions-preview": "/companions-preview",
  "lock-qubi": "/login?preview=lock&companion=qubi",
  "lock-pola": "/login?preview=lock&companion=pola",
  "lock-spin": "/login?preview=lock&companion=spin",
  "lock-enti": "/login?preview=lock&companion=enti",
};

export function applyPreviewHashAlias() {
  const name = window.location.hash.replace(/^#/, "");
  const target = aliases[name];
  if (target) window.history.replaceState(null, "", `#${target}`);
}
