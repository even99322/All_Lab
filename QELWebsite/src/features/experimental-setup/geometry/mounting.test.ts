import { afterAll, describe, expect, it } from "vitest";
import { Box3, Mesh, Raycaster, Vector3 } from "three";
import { createResources } from "../resources";
import {
  dimensions as D,
  conductorTop,
  yigCenterY,
} from "../config/dimensions";
import {
  mounting as M,
  lowestPlateBottom,
  pedestalTop,
  pedestalBottom,
  pedestalHeight,
  stageHeight,
} from "../config/mounting";
const resources = createResources();
afterAll(() => resources.dispose());
describe("reference-guided sample mounting", () => {
  it("holds the sphere on the short white rod, above the board and within the metal window", () => {
    expect(M.rodY).toBe(yigCenterY);
    expect(yigCenterY - D.yig.radius).toBeGreaterThan(conductorTop);
    expect(M.rodY - D.holder.rodRadius).toBeGreaterThan(conductorTop);
    expect(Math.hypot(M.rodStartZ, D.holder.rodRadius)).toBeCloseTo(
      D.yig.radius,
      12,
    );
    expect(M.rodEndZ).toBeLessThan(
      D.holder.clampZ + D.holder.adapterLength / 2,
    );
    expect(M.rodEndZ).toBeGreaterThan(D.holder.clampZ);
    const arm = new Mesh(
      resources.geometry.sampleArm,
      resources.materials.stageBody,
    );
    arm.position.set(0, M.armY, 0);
    arm.updateMatrixWorld(true);
    const bounds = new Box3().setFromObject(arm);
    expect(bounds.min.y).toBeGreaterThan(conductorTop);
    // Actual cutout admits the sphere footprint, while the adjacent frame remains solid.
    for (const x of [-D.yig.radius, 0, D.yig.radius])
      for (const z of [-D.yig.radius, 0, D.yig.radius])
        expect(
          new Raycaster(
            new Vector3(x, 1, z),
            new Vector3(0, -1, 0),
            0,
            2,
          ).intersectObject(arm),
        ).toHaveLength(0);
    expect(
      new Raycaster(
        new Vector3(0.19, 1, 0),
        new Vector3(0, -1, 0),
        0,
        2,
      ).intersectObject(arm).length,
    ).toBeGreaterThan(0);
  });
  it("seats the rear adapter below the arm and the arm directly on the optical plate", () => {
    expect(M.rodY + D.holder.grooveRadius).toBeCloseTo(M.armBottom);
    expect(M.rodY).toBeLessThan(M.armBottom);
    expect((2 * D.yig.radius) / D.holder.windowWidth).toBeLessThan(0.2);
    expect(M.armTop - D.holder.armThickness).toBeCloseTo(M.deckTop);
    expect(lowestPlateBottom).toBeGreaterThan(M.tableTop);
    expect(D.positioning.platePitch).toBeGreaterThan(
      D.positioning.plateThickness,
    );
    const adapter = new Mesh(
      resources.geometry.sampleAdapter,
      resources.materials.stageDark,
    );
    adapter.position.set(0, M.rodY, D.holder.clampZ);
    adapter.updateMatrixWorld(true);
    const adapterBounds = new Box3().setFromObject(adapter);
    expect(adapterBounds.max.y).toBeCloseTo(M.armBottom, 6);
    expect(adapterBounds.min.y).toBeGreaterThan(conductorTop);
    const axial = new Raycaster(
      new Vector3(0, M.rodY, 0.2),
      new Vector3(0, 0, 1),
      0,
      1,
    );
    expect(axial.intersectObject(adapter)).toHaveLength(0);
    axial.ray.origin.x = 0.09;
    expect(axial.intersectObject(adapter).length).toBeGreaterThan(0);
    const arm = new Mesh(
      resources.geometry.sampleArm,
      resources.materials.stageBody,
    );
    arm.position.set(0, M.armY, 0);
    arm.updateMatrixWorld(true);
    const bounds = new Box3().setFromObject(arm);
    expect(bounds.min.y).toBeCloseTo(M.deckTop, 6);
    expect(bounds.max.z).toBeGreaterThan(D.positioning.z);
  });
  it("grounds the left-front reference riser and connects its top to the XYZ stack", () => {
    const riser = new Mesh(
      resources.geometry.box,
      resources.materials.stageMetal,
    );
    riser.position.set(
      D.positioning.x,
      (pedestalTop + pedestalBottom) / 2,
      D.positioning.z,
    );
    riser.scale.set(
      D.positioning.pedestalWidth,
      pedestalHeight,
      D.positioning.pedestalDepth,
    );
    riser.updateMatrixWorld(true);
    const bounds = new Box3().setFromObject(riser);
    expect(bounds.min.y).toBeCloseTo(
      M.tableTop + D.positioning.footThickness,
      6,
    );
    expect(bounds.max.y + stageHeight).toBeCloseTo(lowestPlateBottom, 6);
    expect(bounds.max.z).toBeLessThan(D.table.depth / 2);
    expect(bounds.min.z).toBeGreaterThan(D.waveguide.depth / 2);
  });
  it("retains the setup8 smooth base profile without circumferential ridges", () => {
    resources.geometry.smoothPole.computeBoundingBox();
    const bounds = resources.geometry.smoothPole.boundingBox!;
    expect(bounds.max.y - bounds.min.y).toBeCloseTo(0.65 * 0.9, 6);
    const vertices = resources.geometry.smoothPole.getAttribute("position");
    const radii = [];
    for (let i = 0; i < vertices.count; i++)
      if (Math.abs(vertices.getY(i)) < D.pole.length / 2 - 0.01) {
        radii.push(Math.hypot(vertices.getX(i), vertices.getZ(i)));
      }
    expect(Math.max(...radii) - Math.min(...radii)).toBeLessThan(0.000001);
    expect(Math.max(...radii)).toBeCloseTo(D.pole.radius, 6);
  });
});
