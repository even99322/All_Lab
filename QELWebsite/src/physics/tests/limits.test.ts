// @vitest-environment node
import { describe, it, expect } from "vitest";
import { solveCpa } from "../models/cpa/solver.ts";
import { scanCpa, linearSamples } from "../models/cpa/observables.ts";
import type { CpaConfig } from "../models/cpa/model.ts";
import { base, near } from "./helpers.ts";

describe("explicit limits and input boundaries", () => {
  it("represents zero input without division by zero", () => {
    const r = solveCpa({ ...base, inputPower: 0 });
    expect(r.absorptionFraction).toBeNull();
    expect(r.cpaResidual).toBeNull();
    expect(r.incidentPower).toBe(0);
    expect(r.outgoingPower).toBe(0);
    expect(r.resonatorAmplitude).toEqual({ re: 0, im: 0 });
    expect(r.validationWarnings.some((w) => w.code === "ZERO_INPUT")).toBe(
      true,
    );
  });
  it.each([0, 1, 100])(
    "is transparent at zero external coupling, internal rate %s",
    (gammaInternal) => {
      const r = solveCpa({ ...base, kappaExternal: 0, gammaInternal });
      near(r.outgoingPower, r.incidentPower);
      near(r.absorptionFraction!, 0);
      expect(r.resonatorAmplitude.re).toBe(0);
    },
  );
  it("discloses the undamped isolated-mode branch", () => {
    const r = solveCpa({ ...base, kappaExternal: 0, gammaInternal: 0 });
    expect(
      r.validationWarnings.some((w) => w.code === "UNDRIVEN_ISOLATED_MODE"),
    ).toBe(true);
    expect(r.singularValues).toEqual([1, 1]);
  });
  it("is transparent off resonance even with zero linewidth", () => {
    const r = solveCpa({
      ...base,
      omega: 12,
      kappaExternal: 0,
      gammaInternal: 0,
    });
    near(r.absorptionFraction!, 0);
    expect(
      r.validationWarnings.some((w) => w.code === "UNDRIVEN_ISOLATED_MODE"),
    ).toBe(false);
  });
  it.each([1e-300, 1e-150, 1, 1e150, 1e300, Number.MAX_VALUE])(
    "retains matched CPA over rate scale %s without sum overflow",
    (rate) => {
      const r = solveCpa({
        ...base,
        omega0: 0,
        omega: 0,
        kappaExternal: rate,
        gammaInternal: rate,
      });
      near(r.absorptionFraction!, 1);
      near(r.internalDissipationPower, 1);
      near(r.energyBalanceResidual, 0);
      expect(r.config.kappaExternal).toBe(rate);
    },
  );
  it("preserves tiny resonance transmission rather than cancelling 1+r", () => {
    const r = solveCpa({
      ...base,
      omega0: 0,
      omega: 0,
      kappaExternal: 1,
      gammaInternal: 1e-150,
    });
    expect(r.scatteringMatrix[0][1].re).toBeGreaterThan(0);
    near(r.scatteringMatrix[0][1].re / 1e-150, 1);
  });
  it("handles a huge finite amplitude ratio with fixed Pin", () => {
    const r = solveCpa({ ...base, inputAmplitudeRatio: Number.MAX_VALUE });
    near(r.incidentPower, 1);
    near(r.absorptionFraction!, 0.5);
  });
  it("warns about unresolved detuning and subnormal inputs", () => {
    const r = solveCpa({
      ...base,
      kappaExternal: 1e-310,
      gammaInternal: 1e-310,
    });
    expect(
      r.validationWarnings.some((w) => w.code === "FREQUENCY_RESOLUTION"),
    ).toBe(true);
    expect(
      r.validationWarnings.some((w) => w.code === "SUBNORMAL_PARAMETERS"),
    ).toBe(true);
  });
  it("reveals scaled underflow instead of injecting loss", () => {
    const r = solveCpa({
      ...base,
      omega0: 0,
      omega: 1e300,
      kappaExternal: 1e-300,
      gammaInternal: 1,
    });
    expect(
      r.validationWarnings.some((w) => w.code === "SCALED_UNDERFLOW"),
    ).toBe(true);
    expect(r.config.kappaExternal).toBe(1e-300);
    near(r.absorptionFraction!, 0);
  });
  it.each([
    "omega0",
    "omega",
    "kappaExternal",
    "gammaInternal",
    "inputAmplitudeRatio",
    "inputPower",
  ] as const)("rejects invalid %s", (key) => {
    for (const value of [-1, NaN, Infinity, -Infinity])
      expect(() => solveCpa({ ...base, [key]: value })).toThrow();
  });
  it("rejects wrong units, revisions and nonfinite phase", () => {
    expect(() =>
      solveCpa({ ...base, frequencyUnit: "Hz" } as unknown as CpaConfig),
    ).toThrow();
    for (const configRevision of [-1, 0.5, Number.MAX_SAFE_INTEGER + 1, NaN])
      expect(() => solveCpa({ ...base, configRevision })).toThrow();
    expect(() => solveCpa({ ...base, relativePhase: NaN })).toThrow();
  });
  it("defaults an omitted power while rejecting null runtime values", () => {
    const config = { ...base };
    delete config.inputPower;
    near(solveCpa(config).incidentPower, 1);
    expect(() =>
      solveCpa({ ...base, inputPower: null } as unknown as CpaConfig),
    ).toThrow();
    expect(() => solveCpa(null as unknown as CpaConfig)).toThrow();
  });
  it("reports numerical range failure without fake finite values", () => {
    expect(() =>
      solveCpa({
        ...base,
        omega0: 0,
        omega: 0,
        kappaExternal: 1e-320,
        gammaInternal: 1e-320,
        inputPower: 1e300,
      }),
    ).toThrow(/Float64/);
  });
  it("bounds scans and preserves exact endpoints", () => {
    expect(() => scanCpa(base, "omega", [])).toThrow();
    expect(() => scanCpa(base, "omega", Array(20002).fill(0))).toThrow();
    expect(() => scanCpa(base, "bad" as "omega", [1])).toThrow();
    expect(() => linearSamples(0, 1, 1)).toThrow();
    const v = linearSamples(1e308, -1e308, 3);
    expect(v).toEqual([1e308, 0, -1e308]);
  });
});
