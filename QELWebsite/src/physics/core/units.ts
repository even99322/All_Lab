import { finite, representable } from "./errors.ts";
export const hzToRadPerSecond = (hz: number) =>
  representable(finite(hz, "Hz") * (2 * Math.PI), "angular frequency");
export const radPerSecondToHz = (omega: number) =>
  finite(omega, "rad/s") / (2 * Math.PI);
export const ghzToRadPerSecond = (ghz: number) => hzToRadPerSecond(ghz * 1e9);
export const mhzToRadPerSecond = (mhz: number) => hzToRadPerSecond(mhz * 1e6);
