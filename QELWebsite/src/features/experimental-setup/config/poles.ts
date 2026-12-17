import { dimensions as D } from "./dimensions";

/** Thickness reductions relative to setup8, along the pole axis only. */
export const poleThickness = { upper: 0.9, lower: 0.8 } as const;
export const lowerRoofY = D.waveguide.y - D.waveguide.substrateThickness / 2;
export const originalLowerSeatY =
  -D.housing.centerY + D.housing.height / 2 - 0.05 + 0.11 / 2;
/** Latest user request: the cap is nearly the same height as the lower pole. */
export const lowerCapHeight = D.pole.length * poleThickness.lower * 1.06;
export const lowerSeatY = lowerRoofY - lowerCapHeight;
export function lowerAssemblyY(y: number) {
  return lowerSeatY + (y - originalLowerSeatY) * poleThickness.lower;
}
export const poles = {
  upper: {
    scaleY: poleThickness.upper,
    length: D.pole.length * poleThickness.upper,
    centerY: D.pole.centerY + ((1 - poleThickness.upper) * D.pole.length) / 2,
    housingY: D.housing.centerY,
  },
  lower: {
    scaleY: poleThickness.lower,
    length: D.pole.length * poleThickness.lower,
    centerY: lowerAssemblyY(-D.pole.centerY),
    housingY:
      -D.housing.centerY +
      lowerAssemblyY(originalLowerSeatY) -
      originalLowerSeatY,
  },
} as const;
export function poleForSide(side: number) {
  return side === 1 ? poles.upper : poles.lower;
}
