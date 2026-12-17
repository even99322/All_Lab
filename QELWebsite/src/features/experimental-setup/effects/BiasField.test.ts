import { poles } from "../config/poles";
import { describe, expect, it } from "vitest";
import { Box3 } from "three";
import { dimensions as D } from "../config/dimensions";
import { createRuntime } from "../config/stages";
import { createResources } from "../resources";
import { BiasField } from "./BiasField";

describe("pole-gap magnetic field", () => {
  it("stays hidden in the overview and final macro/theory views, including reverse scrolling", () => {
    const resources = createResources();
    const field = new BiasField(resources);
    const runtime = createRuntime();
    for (const [progress, visible] of [
      [0, false],
      [0.18, true],
      [0.37, true],
      [0.56, true],
      [0.78, false],
      [1, false],
      [0.37, true],
      [0, false],
    ] as const) {
      runtime.progress = progress;
      field.step(runtime);
      expect(field.group.visible).toBe(visible);
    }
    field.dispose();
    resources.dispose();
  });

  it("keeps the field endpoints on the opposing pole faces as the detail view opens", () => {
    const resources = createResources();
    const field = new BiasField(resources);
    const runtime = createRuntime();
    for (const [progress, explode] of [
      [0.37, 0],
      [0.56, 1],
    ] as const) {
      runtime.progress = progress;
      field.step(runtime);
      field.group.updateMatrixWorld(true);
      const lines = field.group.getObjectByName("Magnetic-field-lines")!;
      const bounds = new Box3().setFromObject(lines);
      const face =
        poles.upper.centerY +
        explode * D.pole.explodedTravel -
        poles.upper.length / 2;
      expect(bounds.max.y).toBeCloseTo(face, 2);
      expect(bounds.min.y).toBeCloseTo(
        poles.lower.centerY -
          explode * D.pole.explodedTravel +
          poles.lower.length / 2,
        2,
      );
      expect(bounds.max.x).toBeGreaterThan(D.pole.radius);
      expect(bounds.min.x).toBeLessThan(-D.pole.radius);
    }
    field.dispose();
    resources.dispose();
  });
});
