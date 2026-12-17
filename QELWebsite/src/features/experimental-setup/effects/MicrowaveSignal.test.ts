import { describe, expect, it } from "vitest";
import { Mesh, ShaderMaterial, type BufferGeometry } from "three";
import { conductorTop, dimensions as D } from "../config/dimensions";
import {
  microwaveCableCurve,
  microwaveSignalRoute,
} from "../config/transmission";
import { createRuntime } from "../config/stages";
import { MicrowaveSignal } from "./MicrowaveSignal";

describe("physical microwave signal route", () => {
  it("enters through the actual left cable, follows the center conductor and leaves through the right cable without gaps", () => {
    const route = microwaveSignalRoute();
    for (let i = 1; i < route.length; i++)
      expect(
        route[i - 1]!.curve.getPoint(1).distanceTo(route[i]!.curve.getPoint(0)),
      ).toBeLessThan(1e-10);
    for (const t of [0, 0.25, 0.5, 0.75, 1]) {
      expect(
        route[0]!.curve
          .getPointAt(t)
          .distanceTo(microwaveCableCurve(-1).getPointAt(1 - t)),
      ).toBeLessThan(1e-7);
      expect(
        route[4]!.curve
          .getPointAt(t)
          .distanceTo(microwaveCableCurve(1).getPointAt(t)),
      ).toBeLessThan(1e-7);
      const point = route[2]!.curve.getPoint(t);
      expect(point.x).toBeCloseTo((t - 0.5) * D.waveguide.length, 10);
      expect(point.y - route[2]!.coreRadius).toBeGreaterThan(conductorTop);
      expect(point.z).toBe(0);
    }
    expect(route[0]!.curve.getPoint(0).x).toBeLessThan(-D.waveguide.length / 2);
    expect(route[4]!.curve.getPoint(1).x).toBeGreaterThan(
      D.waveguide.length / 2,
    );
  });
  it("shows transport only in zoomed apparatus stages and uses the shared pausable scene clock", () => {
    const signal = new MicrowaveSignal();
    const runtime = createRuntime();
    const material = (
      signal.group.children[1] as Mesh<BufferGeometry, ShaderMaterial>
    ).material;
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
      signal.step(runtime);
      expect(signal.group.visible).toBe(visible);
    }
    runtime.progress = 0.37;
    runtime.time = 1;
    signal.step(runtime);
    const before = material.uniforms.travel!.value;
    runtime.time = 2;
    signal.step(runtime);
    expect(material.uniforms.travel!.value).toBeGreaterThan(before);
    const frozen = material.uniforms.travel!.value;
    signal.step(runtime);
    expect(material.uniforms.travel!.value).toBe(frozen);
    signal.dispose();
  });
  it("disposes both owned meshes and shader materials", () => {
    const signal = new MicrowaveSignal();
    let disposed = 0;
    for (const child of signal.group.children) {
      const mesh = child as Mesh<BufferGeometry, ShaderMaterial>;
      mesh.geometry.addEventListener("dispose", () => disposed++);
      mesh.material.addEventListener("dispose", () => disposed++);
    }
    signal.dispose();
    expect(disposed).toBe(4);
  });
});
