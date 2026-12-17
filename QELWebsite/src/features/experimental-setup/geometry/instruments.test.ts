import { poles } from "../config/poles";
import { describe, expect, it } from "vitest";
import { Vector3 } from "three";
import {
  instruments as I,
  dcLeadRoute,
  instrumentOverviewOpacity,
  vnaCableExtension,
  vnaPortPosition,
  instrumentWorldPosition,
  microwaveGuides,
} from "../config/instruments";
import { microwaveCableCurve } from "../config/transmission";
import { dimensions as D } from "../config/dimensions";

describe("reference-guided instrument connections", () => {
  it("uses two DC sources, four front RF ports and two distinct microwave outputs", () => {
    expect(I.dc.x).toHaveLength(2);
    expect(I.ports.map((p) => p.id)).toEqual([1, 3, 2, 4]);
    expect(new Set(I.activePorts).size).toBe(2);
    expect(I.activePorts).toEqual([1, 2]);
    expect(instrumentWorldPosition(0, 0, I.rackDepth / 2).x).toBeLessThan(
      -D.table.width / 2,
    );
    expect(I.floorY).toBeCloseTo(D.table.y - D.table.height / 2 - 0.045);
  });
  it.each([-1, 1] as const)(
    "joins the existing %s-side cable to its own front RF connector",
    (side) => {
      const extension = vnaCableExtension(side);
      expect(
        extension.getPoint(0).distanceTo(microwaveCableCurve(side).getPoint(1)),
      ).toBeLessThan(1e-8);
      expect(
        extension.getPoint(1).distanceTo(vnaPortPosition(side === -1 ? 1 : 2)),
      ).toBeLessThan(1e-8);
      for (const point of extension.getPoints(256)) {
        // The added connector path must clear the table volume and studio floor.
        expect(point.y - 0.05).toBeGreaterThan(I.floorY);
        const overTable =
          Math.abs(point.x) < D.table.width / 2 + 0.05 &&
          Math.abs(point.z) < D.table.depth / 2 + 0.05;
        if (overTable)
          expect(point.y - 0.05).toBeGreaterThan(
            D.table.y + D.table.height / 2,
          );
      }
    },
  );
  it.each([0, 1] as const)(
    "keeps DC %s's positive/negative output pair attached to one magnetic piece",
    (dc) => {
      const side = dc === 0 ? 1 : -1;
      for (const lead of [-1, 1] as const) {
        const route = dcLeadRoute(dc, lead);
        const outputTip = instrumentWorldPosition(
          I.dc.x[dc] + 0.8,
          I.dc.y + lead * 0.1,
          I.frontZ + 0.042 + 0.074 / 2,
        );
        const magnetTip = new Vector3(
          0.72 + lead * 0.115,
          (side === 1 ? poles.upper : poles.lower).housingY + 0.15,
          -D.housing.depth / 2 - 0.025 - 0.06 / 2,
        );
        expect(route.getPoint(0).distanceTo(outputTip)).toBeLessThan(1e-8);
        expect(route.getPoint(1).distanceTo(magnetTip)).toBeLessThan(1e-8);
        expect(Math.sign(route.getPoint(1).y)).toBe(side);
      }
    },
  );
  it("rotates the complete rack counterclockwise to face the magnet, and raises RF ports for gently descending cable paths", () => {
    const front = instrumentWorldPosition(0, 0, 1)
      .sub(instrumentWorldPosition(0, 0, 0))
      .normalize();
    expect(front.x).toBeCloseTo(1, 8);
    expect(front.z).toBeCloseTo(0, 8);
    const towardMagnet = new Vector3(-I.rackX, 0, 0).normalize();
    expect(front.dot(towardMagnet)).toBeCloseTo(1, 8);
    expect(Math.abs(vnaPortPosition(1).y - D.waveguide.y)).toBeLessThan(0.8);
    expect(I.dc.y - I.dc.height / 2 - 0.04).toBeCloseTo(I.dcShelfY, 8);
    expect(I.vna.y - I.vna.height / 2 - 0.08).toBeCloseTo(I.vnaShelfY, 8);
  });
  it("routes the right blue cable behind the apparatus with a gentle descent and continuous tangent", () => {
    const cable = microwaveCableCurve(1);
    const extension = vnaCableExtension(1);
    for (const p of cable.getPoints(128)) {
      expect(p.z).toBeLessThanOrEqual(0.001);
      expect(p.y).toBeGreaterThan(-0.8);
    }
    for (const p of extension.getPoints(128)) {
      if (p.x > -4.0) expect(p.z).toBeLessThan(-2.4);
      expect(p.y).toBeGreaterThan(-0.8);
    }
    expect(cable.getTangent(1).dot(extension.getTangent(0))).toBeGreaterThan(
      0.999,
    );
  });
  it("anchors all four cable guides on the table and carries both actual blue paths", () => {
    const guides = microwaveGuides();
    expect(guides).toHaveLength(4);
    const paths = [
      microwaveCableCurve(-1),
      microwaveCableCurve(1),
      vnaCableExtension(1),
      vnaCableExtension(1),
    ];
    const parameters = [0.55, 0.55, 1 / 3, 1 / 2];
    guides.forEach((g, i) => {
      expect(
        g.point.distanceTo(paths[i]!.getPoint(parameters[i]!)),
      ).toBeLessThan(1e-8);
      expect(Math.abs(g.base.x)).toBeLessThan(D.table.width / 2 - 0.15);
      expect(Math.abs(g.base.z)).toBeLessThan(D.table.depth / 2 - 0.15);
      expect(g.base.y).toBeCloseTo(D.table.y + D.table.height / 2, 8);
      expect(g.point.y).toBeGreaterThan(g.base.y);
    });
  });
  it("restores instrument context on reverse scroll while hiding it before each detail stage", () => {
    const sequence = [0, 0.18, 0.37, 0.56, 0.78, 1, 0.37, 0.18, 0];
    expect(sequence.map((p) => instrumentOverviewOpacity(p) > 0.002)).toEqual([
      true,
      false,
      false,
      false,
      false,
      false,
      false,
      false,
      true,
    ]);
    expect(instrumentOverviewOpacity(0.09)).toBeGreaterThan(0);
    expect(instrumentOverviewOpacity(0.09)).toBeLessThan(1);
  });
});
