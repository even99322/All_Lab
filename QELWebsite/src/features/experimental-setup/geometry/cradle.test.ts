import { poles } from "../config/poles";
import { afterAll, describe, expect, it } from "vitest";
import { Box3, Mesh, Raycaster, Vector3 } from "three";
import { dimensions as D } from "../config/dimensions";
import { cradle as C, cradleSeatY, boardBottom } from "../config/cradle";
import { createResources } from "../resources";
const resources = createResources();
const cap = new Mesh(
  resources.geometry.printedCradle,
  resources.materials.cradle,
);
cap.updateMatrixWorld(true);
afterAll(() => resources.dispose());
describe("circular printed pole cover", () => {
  it("seats above the housing neck and supports the board directly on its circular roof", () => {
    const bounds = new Box3().setFromObject(cap);
    expect(bounds.min.y).toBeCloseTo(cradleSeatY, 6);
    expect(bounds.max.y).toBeCloseTo(boardBottom, 6);
    expect(bounds.max.x).toBeCloseTo(C.outerRadius, 6);
    expect(bounds.max.z).toBeCloseTo(C.outerRadius, 6);
    for (const x of [-0.3, 0, 0.3]) {
      const hits = new Raycaster(
        new Vector3(x, boardBottom + 0.02, 0),
        new Vector3(0, -1, 0),
        0,
        0.1,
      ).intersectObject(cap);
      expect(hits.length).toBeGreaterThan(0);
      expect(hits[0]!.point.y).toBeCloseTo(boardBottom, 6);
    }
  });
  it("fits around the round lower pole with a real hollow cavity and no metal intersection", () => {
    for (const y of [
      cradleSeatY + 0.01,
      poles.lower.centerY,
      poles.lower.centerY + poles.lower.length / 2,
    ]) {
      const hits = new Raycaster(
        new Vector3(0, y, 0),
        new Vector3(1, 0, 0),
        0,
        1,
      ).intersectObject(cap);
      expect(hits.length).toBeGreaterThan(0);
      expect(hits[0]!.point.x).toBeCloseTo(C.innerRadius, 3);
      expect(hits[0]!.point.x).toBeGreaterThan(D.pole.radius);
    }
    const face = poles.lower.centerY + poles.lower.length / 2;
    const up = new Raycaster(
      new Vector3(0, face, 0),
      new Vector3(0, 1, 0),
      0,
      1,
    ).intersectObject(cap);
    expect(up[0]!.point.y).toBeCloseTo(boardBottom - C.roofThickness, 6);
    expect(up[0]!.point.y).toBeGreaterThan(face);
  });
  it("stays under the board and inside both rigid side plates", () => {
    expect(C.outerRadius).toBeLessThan(D.waveguide.depth / 2);
    expect(C.outerRadius).toBeLessThan(D.frame.spacing / 2 - D.frame.depth / 2);
    for (const x of [-0.54, 0, 0.54])
      for (const z of [-0.54, 0, 0.54])
        expect(
          new Raycaster(
            new Vector3(x, boardBottom + 0.001, z),
            new Vector3(0, 1, 0),
            0,
            D.waveguide.substrateThickness,
          ).intersectObject(cap),
        ).toHaveLength(0);
  });
});
