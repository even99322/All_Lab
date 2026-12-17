import { Mesh, Vector3 } from "three";
import { describe, expect, it, vi } from "vitest";
import { createResources } from "../resources";
import { quantum as Q } from "../config/quantum";
import { createRuntime } from "../config/stages";
import { QuantumModeAnimator, wavyPoints } from "./QuantumModeAnimator";
describe("photon–magnon reference topology (coupled-mode model)", () => {
  it("has one photon mode, one magnon mode and one traveling wave, without a mirror", () => {
    const resources = createResources();
    const model = new QuantumModeAnimator(resources);
    try {
      expect(model.group.getObjectByName("shared-waveguide")).toBeInstanceOf(
        Mesh,
      );
      expect(model.group.getObjectByName("photon-mode")).toBeInstanceOf(Mesh);
      expect(model.group.getObjectByName("magnon-mode")).toBeInstanceOf(Mesh);
      expect(
        model.group.getObjectByName("reflecting-termination"),
      ).toBeUndefined();
      for (const name of [
        "coherent-J",
        "dissipative-Gamma",
        "photon-intrinsic-beta",
        "magnon-intrinsic-alpha",
        "photon-external-kappa",
        "magnon-external-gamma",
        "traveling-wave",
      ])
        expect(model.group.getObjectByName(name)).toBeDefined();
    } finally {
      model.dispose();
      resources.dispose();
    }
  });
  it("draws J above and Γ below the two modes, both two-way", () => {
    const resources = createResources();
    const model = new QuantumModeAnimator(resources);
    try {
      const modeY = Q.modes[0]!.position[1];
      for (const [name, above] of [
        ["coherent-J", true],
        ["dissipative-Gamma", false],
      ] as const) {
        expect(model.group.getObjectByName(`${name}-arrow`)).toBeDefined();
        expect(
          model.group.getObjectByName(`${name}-arrow-start`),
        ).toBeDefined();
        const ys = model.group.children
          .filter((c) => c.name.startsWith(`${name}-arrow`))
          .map((c) => c.position.y);
        for (const y of ys) expect(y > modeY).toBe(above);
      }
      expect(Q.labels.quantumJ[1]).toBeGreaterThan(modeY);
      expect(Q.labels.quantumGamma[1]).toBeLessThan(modeY);
    } finally {
      model.dispose();
      resources.dispose();
    }
  });
  it("sends κ and γ down into the traveling wave and β, α away from it", () => {
    const resources = createResources();
    const model = new QuantumModeAnimator(resources);
    try {
      const barY = Q.reservoir[0]![1];
      for (const name of ["photon-external-kappa", "magnon-external-gamma"]) {
        const line = model.group.getObjectByName(name)!;
        expect(line.userData.end[1]).toBeLessThan(barY + 0.05);
        expect(
          model.group.getObjectByName(`${name}-arrow`)!.userData.outward.y,
        ).toBeLessThan(0);
      }
      for (const name of ["photon-intrinsic-beta", "magnon-intrinsic-alpha"])
        expect(
          model.group.getObjectByName(`${name}-arrow`)!.userData.outward.y,
        ).toBeGreaterThan(0);
      const wave = model.group.getObjectByName("traveling-wave-arrow")!;
      expect(wave.userData.outward.x).toBeCloseTo(1, 12);
    } finally {
      model.dispose();
      resources.dispose();
    }
  });
  it("keeps loss arrowheads fixed while the flow arrows loop", () => {
    const resources = createResources();
    const model = new QuantumModeAnimator(resources);
    try {
      const runtime = createRuntime();
      runtime.progress = 1;
      model.step(runtime);
      const fixed = model.group.children.filter(
        (c) =>
          c.name.endsWith("-arrow") &&
          /intrinsic|external|traveling-wave-arrow/.test(c.name),
      );
      expect(fixed).toHaveLength(5);
      const positions = fixed.map((c) => c.position.clone());
      runtime.time = 8;
      model.step(runtime);
      fixed.forEach((arrow, index) => {
        expect(arrow.position.distanceTo(positions[index]!)).toBe(0);
        expect(
          new Vector3(0, 1, 0)
            .applyQuaternion(arrow.quaternion)
            .dot(arrow.userData.outward),
        ).toBeCloseTo(1, 12);
      });
    } finally {
      model.dispose();
      resources.dispose();
    }
  });
  it("tapers the wavy line to the straight endpoints", () => {
    const p = wavyPoints([0, 0, 0], [1, 0, 0]);
    expect(p[0]).toEqual([0, 0, 0]);
    expect(p.at(-1)![0]).toBeCloseTo(1, 12);
    expect(p.at(-1)![1]).toBeCloseTo(0, 12);
    expect(Math.max(...p.map((q) => Math.abs(q[1])))).toBeGreaterThan(0.01);
  });
  it("disposes owned geometry without disposing shared resources", () => {
    const resources = createResources();
    const model = new QuantumModeAnimator(resources);
    const shared = vi.spyOn(resources.geometry.cube, "dispose");
    const own = model.group.getObjectByName("coherent-J") as Mesh;
    const dispose = vi.spyOn(own.geometry, "dispose");
    model.dispose();
    expect(dispose).toHaveBeenCalledOnce();
    expect(shared).not.toHaveBeenCalled();
    resources.dispose();
  });
});
