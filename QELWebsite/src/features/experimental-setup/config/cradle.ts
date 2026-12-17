import { dimensions as D } from "./dimensions";
import { lowerAssemblyY, originalLowerSeatY, poleThickness } from "./poles";
/** Hollow circular cap fits over the lower round pole; its roof carries the board. */
export const boardBottom = D.waveguide.y - D.waveguide.substrateThickness / 2;
export const cradleSeatY = lowerAssemblyY(originalLowerSeatY);
export const cradle = {
  innerRadius: D.pole.radius + 0.009,
  outerRadius: D.pole.radius + 0.085,
  bottomY: cradleSeatY,
  topY: boardBottom,
  roofThickness: 0.065 * poleThickness.lower,
} as const;
