import { PerspectiveCamera, Vector3 } from "three";
import { describe, expect, it } from "vitest";
import {
  equipmentFocusPose,
  equipmentSizes,
  equipmentUnits,
} from "./equipment";
import { instrumentOverviewOpacity } from "./instruments";
import { storyEnd } from "./stages";
describe("equipment inspection framing", () => {
  it("fits the full rotation envelope on landscape and narrow model panes", () => {
    for (const aspect of [0.55, 0.95, 1.7, 2.2])
      for (const unit of equipmentUnits) {
        const pose = equipmentFocusPose(unit.id, aspect),
          camera = new PerspectiveCamera(pose.fov, aspect, 0.025, 70);
        camera.position.set(...pose.camera);
        camera.lookAt(new Vector3(...pose.target));
        camera.updateMatrixWorld(true);
        const radius = Math.hypot(...equipmentSizes[unit.kind]) / 2;
        for (const offset of [
          [radius, 0, 0],
          [-radius, 0, 0],
          [0, radius, 0],
          [0, -radius, 0],
          [0, 0, radius],
          [0, 0, -radius],
        ]) {
          const point = new Vector3(...unit.position)
            .add(new Vector3(...offset))
            .project(camera);
          expect(Math.abs(point.x)).toBeLessThan(1);
          expect(Math.abs(point.y)).toBeLessThan(1);
          expect(point.z).toBeLessThan(1);
        }
      }
  });
  it("restores all instruments after the theory scene and hides them in the existing detail stages", () => {
    expect(instrumentOverviewOpacity(0)).toBe(1);
    for (const p of [0.18, 0.37, 0.56, 0.78, 1])
      expect(instrumentOverviewOpacity(p)).toBe(0);
    expect(instrumentOverviewOpacity(storyEnd)).toBe(1);
  });
});

describe("latest left/right equipment placement", () => {
  it("leaves only SHFQC on the right and fits both RF sources below VNA without overlapping the cases", () => {
    const right = equipmentUnits.filter((unit) => unit.position[0] > 0);
    expect(right.map((unit) => unit.id)).toEqual(["quantum-controller"]);
    const vertical = [
      "rf-signal-generator-1",
      "rf-signal-generator-2",
      "vna",
    ].map((id) => equipmentUnits.find((unit) => unit.id === id)!);
    for (let i = 0; i < vertical.length - 1; i++) {
      const lower = vertical[i]!,
        upper = vertical[i + 1]!;
      expect(lower.position[0]).toBeLessThan(0);
      expect(
        lower.position[1] + equipmentSizes[lower.kind][1] / 2,
      ).toBeLessThan(upper.position[1] - equipmentSizes[upper.kind][1] / 2);
    }
    const spectrum = equipmentUnits.find(
        (unit) => unit.id === "spectrum-analyzer",
      )!,
      dc = equipmentUnits.find((unit) => unit.id === "dc-source")!;
    expect(spectrum.position[0]).toBeLessThan(0);
    expect(
      spectrum.position[1] - equipmentSizes[spectrum.kind][1] / 2,
    ).toBeGreaterThan(dc.position[1] + equipmentSizes.dc[1] / 2);
  });
});

it("keeps the entire right stand outside the optical plate footprint", () => {
  const right = equipmentUnits.find(
    (unit) => unit.id === "quantum-controller",
  )!;
  const minX =
    right.position[0] -
    ((4.92 / 2) * Math.cos(right.yaw) +
      (3.6 / 2) * Math.abs(Math.sin(right.yaw)));
  expect(minX).toBeGreaterThan(8.2 / 2 + 0.2);
});

it("places the larger computer ahead and left of VNA, facing the same way", () => {
  const computer = equipmentUnits.find((unit) => unit.id === "code-generator")!,
    vna = equipmentUnits.find((unit) => unit.id === "vna")!;
  expect(computer.position[0]).toBeLessThan(vna.position[0]);
  expect(computer.position[2] - equipmentSizes.computer[0] / 2).toBeGreaterThan(
    vna.position[2],
  );
  expect(computer.yaw).toBe(vna.yaw);
  expect(equipmentSizes.computer[0]).toBeGreaterThan(equipmentSizes.vna[0]);
});
