import { afterAll, describe, expect, it } from "vitest";
import { Box3, Mesh, Vector3 } from "three";
import { dimensions as D, yigCenterY } from "../config/dimensions";
import { poles, originalLowerSeatY } from "../config/poles";
import { cradle as C, boardBottom } from "../config/cradle";
import { createResources } from "../resources";
const R = createResources();
afterAll(() => R.dispose());
describe("latest asymmetric magnetic pole correction", () => {
  it.each(["upper", "lower"] as const)(
    "makes the actual %s mesh thinner along its axis without changing its diameter",
    (side) => {
      const p = poles[side];
      const mesh = new Mesh(R.geometry.smoothPole, R.materials.poles);
      mesh.position.y = p.centerY;
      mesh.scale.y = p.scaleY;
      const b = new Box3().setFromObject(mesh);
      expect(b.max.y - b.min.y).toBeCloseTo(
        0.585 * (side === "upper" ? 0.9 : 0.8),
        6,
      );
      expect(b.max.x - b.min.x).toBeCloseTo(D.pole.radius * 2, 6);
      if (side === "upper")
        expect(b.max.y).toBeCloseTo(D.pole.centerY + D.pole.length / 2, 6);
    },
  );
  it("makes the actual cap nearly as tall as the lower pole and keeps the full support chain in contact", () => {
    const cap = new Mesh(R.geometry.printedCradle, R.materials.cradle);
    const b = new Box3().setFromObject(cap);
    expect((b.max.y - b.min.y) / poles.lower.length).toBeCloseTo(1.06, 6);
    expect(b.max.y).toBeCloseTo(boardBottom, 6);
    const neckTop =
      poles.lower.housingY + D.housing.height / 2 - 0.05 + 0.11 / 2;
    expect(b.min.y).toBeCloseTo(neckTop, 6);
    expect(poles.lower.centerY + poles.lower.length / 2).toBeLessThan(
      C.topY - C.roofThickness,
    );
    expect(poles.lower.housingY + D.housing.centerY).toBeCloseTo(
      C.bottomY - originalLowerSeatY,
      6,
    );
  });
  it("keeps the actual YIG center equidistant from the front and back edges of the board", () => {
    const board = new Mesh(R.geometry.box, R.materials.substrate);
    board.scale.set(
      D.waveguide.length,
      D.waveguide.substrateThickness,
      D.waveguide.depth,
    );
    board.position.set(0, D.waveguide.y, D.waveguide.z);
    const yig = new Mesh(R.geometry.sphere, R.materials.yig);
    yig.scale.setScalar(D.yig.radius);
    yig.position.set(0, yigCenterY, D.yig.z);
    const b = new Box3().setFromObject(board);
    const center = new Box3().setFromObject(yig).getCenter(new Vector3());
    expect(center.z - b.min.z).toBeCloseTo(b.max.z - center.z, 8);
    expect(center.z).toBeCloseTo((b.min.z + b.max.z) / 2, 8);
    expect(center.x).toBeCloseTo((b.min.x + b.max.x) / 2, 8);
  });
});
