import type { VectorTuple } from "./stages";
/**
 * Abstract reference only: one cavity photon mode a and one magnon mode m,
 * both open to the same traveling wave (coupled-mode model).
 * J: coherent coupling; Γ = √(κγ): dissipative coupling through the traveling wave;
 * β/α: intrinsic loss; κ/γ: external loss into the traveling wave.
 */
export const quantum = {
  modes: [
    { id: "photon", position: [-1.2, 0.62, 0] as VectorTuple },
    { id: "magnon", position: [-0.05, 0.62, 0] as VectorTuple },
  ],
  /** Shared traveling-wave line: left and right ends at bar height. */
  reservoir: [
    [-1.85, 0.12, 0.06],
    [0.7, 0.12, 0.06],
  ] as VectorTuple[],
  labels: {
    quantumPhoton: [-1.2, 0.78, 0] as VectorTuple,
    quantumMagnon: [-0.05, 0.78, 0] as VectorTuple,
    quantumJ: [-0.625, 1.06, 0] as VectorTuple,
    quantumGamma: [-0.625, 0.37, 0] as VectorTuple,
    quantumBeta: [-1.66, 1.02, 0] as VectorTuple,
    quantumAlpha: [0.41, 1.02, 0] as VectorTuple,
    quantumKappa: [-1.42, 0.3, 0.04] as VectorTuple,
    quantumRadiation: [0.22, 0.3, 0.04] as VectorTuple,
    quantumWave: [-1.05, 0.03, 0.06] as VectorTuple,
  },
};
