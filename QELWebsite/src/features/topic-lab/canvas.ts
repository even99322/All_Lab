/** Shared canvas helpers. */
export function reducedMotion() {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}
export type Palette = Readonly<{
  bg: string;
  line: string;
  text: string;
  muted: string;
  accent: string;
  info: string;
  warn: string;
  surface: string;
}>;
export function readPalette(el: HTMLElement): Palette {
  const css = getComputedStyle(el);
  const v = (name: string, fallback: string) =>
    css.getPropertyValue(name).trim() || fallback;
  return {
    bg: v("--color-scene-bg", "#0b1522"),
    line: v("--color-border-strong", "#3a5566"),
    text: v("--color-text-secondary", "#b8c7d0"),
    muted: v("--color-text-muted", "#7f93a3"),
    accent: v("--color-accent", "#62d2c0"),
    info: v("--color-info", "#7fb2ff"),
    warn: v("--color-warning", "#f0b45a"),
    surface: v("--color-surface", "#13202c"),
  };
}
export function withAlpha(color: string, alpha: number) {
  const a = Number.isFinite(alpha) ? Math.max(0, Math.min(1, alpha)) : 0;
  if (color.startsWith("#")) {
    const hex =
      color.length === 4 ? color.replace(/#(.)(.)(.)/, "#$1$1$2$2$3$3") : color;
    const n = parseInt(hex.slice(1, 7), 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  }
  const m = color.match(/rgba?\(([^)]+)\)/);
  if (m) {
    const [r, g, b] = m[1]!.split(",").map((s) => s.trim());
    return `rgba(${r},${g},${b},${a})`;
  }
  return color;
}
/** Resize a canvas to its CSS box × devicePixelRatio; returns CSS size. */
export function fitCanvas(
  el: HTMLCanvasElement,
  ctx: CanvasRenderingContext2D,
) {
  const dpr = window.devicePixelRatio || 1;
  const w = el.clientWidth,
    h = el.clientHeight;
  if (el.width !== Math.round(w * dpr) || el.height !== Math.round(h * dpr)) {
    el.width = Math.round(w * dpr);
    el.height = Math.round(h * dpr);
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { w, h };
}
