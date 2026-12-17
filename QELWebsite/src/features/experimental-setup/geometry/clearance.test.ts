import { describe, it, expect } from "vitest";
import { Mesh, Raycaster, Vector3 } from "three";
import { createResources } from "../resources";
import {
  dimensions as D,
  framePlateRotation,
  conductorTop,
} from "../config/dimensions";

describe("machined side-opening clearance", () => {
  it("lets the entire board pass through both side plates along X without intersecting metal", () => {
    const resources = createResources();
    try {
      for (const side of [-1, 1]) {
        const plate = new Mesh(
          resources.geometry.sidePlate,
          resources.materials.frame,
        );
        plate.rotation.set(...framePlateRotation);
        plate.position.set(
          (side * D.frame.spacing) / 2,
          D.frame.centerY,
          D.frame.z,
        );
        plate.updateMatrixWorld(true);
        for (const y of [
          D.waveguide.y - D.waveguide.substrateThickness / 2,
          D.waveguide.y,
          conductorTop,
        ]) {
          for (const z of [-D.waveguide.depth / 2, 0, D.waveguide.depth / 2]) {
            const ray = new Raycaster(
              new Vector3(-5, y, z),
              new Vector3(1, 0, 0),
            );
            expect(ray.intersectObject(plate)).toHaveLength(0);
          }
        }
        // The plate remains real, solid geometry outside the opening.
        const solid = new Raycaster(
          new Vector3(-5, D.frame.centerY + D.frame.height / 2 - 0.1, 0),
          new Vector3(1, 0, 0),
        );
        expect(solid.intersectObject(plate).length).toBeGreaterThan(0);
      }
    } finally {
      resources.dispose();
    }
  });
});
