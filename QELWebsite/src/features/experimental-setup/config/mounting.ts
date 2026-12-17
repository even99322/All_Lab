import { dimensions as D, yigCenterY } from "./dimensions";

/** Flat windowed arm and rear grooved adapter from the supplied photographs. */
const armBottom = yigCenterY + D.holder.grooveRadius;
const armTop = armBottom + D.holder.armThickness;
export const mounting = {
  rodStartZ: Math.sqrt(D.yig.radius ** 2 - D.holder.rodRadius ** 2),
  rodEndZ: D.holder.rodEndZ,
  rodY: yigCenterY,
  clampY: yigCenterY,
  armTop,
  armBottom,
  armY: armTop - D.holder.armThickness / 2,
  deckTop: armBottom,
  tableTop: D.table.y + D.table.height / 2,
};
export const lowestPlateBottom =
  mounting.deckTop -
  (D.positioning.plates - 1) * D.positioning.platePitch -
  D.positioning.plateThickness;
export const stageHeight = D.positioning.tierHeights.reduce(
  (sum, height) => sum + height,
  0,
);
export const pedestalTop = lowestPlateBottom - stageHeight;
export const pedestalBottom = mounting.tableTop + D.positioning.footThickness;
export const pedestalHeight = pedestalTop - pedestalBottom;
