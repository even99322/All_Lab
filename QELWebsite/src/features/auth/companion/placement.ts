import { companionDefinitions, type CompanionId } from "./manager";

interface Viewport {
  left: number;
  top: number;
  width: number;
  height: number;
  keyboardOpen: boolean;
}

interface PanelBounds {
  left: number;
  top: number;
  width: number;
  contentTop: number;
  headroom?: number;
}

export const clamp = (n: number, min: number, max: number) =>
  Math.max(min, Math.min(n, max));

/** All coordinates are CSS pixels. Front artwork is clipped above the form content. */
export function placeCompanion(
  id: CompanionId,
  panel: PanelBounds,
  view: Viewport,
) {
  const profile = companionDefinitions.find((item) => item.id === id)!;
  const gutter = 8;
  const compact = view.width < 630;
  const viewportSize = view.width * (compact ? 0.31 : 0.28);
  const preferredSize = Math.min(
    profile.size,
    panel.width * 0.53,
    viewportSize,
  );
  const exposure = profile.reveal + (compact ? 0.012 : 0);
  const availableAbove = (panel.headroom ?? Infinity) / (exposure - 0.13);
  const size = Math.floor(
    Math.min(preferredSize, view.height * 0.36, availableAbove),
  );
  const inset = compact ? size * 0.3 : profile.offset;
  const desiredCenter = panel.left + panel.width - inset;
  const center = clamp(
    desiredCenter,
    view.left + gutter + size / 2,
    view.left + view.width - gutter - size / 2,
  );
  const frontLimit = Math.max(0, panel.contentTop - panel.top - 7);
  return {
    size,
    x: center - panel.left - size / 2,
    y: -size * exposure,
    frontLimit,
    tucked:
      size < 66 ||
      (view.keyboardOpen &&
        (view.height < 480 || panel.top - view.top < size * 0.6)),
  };
}
