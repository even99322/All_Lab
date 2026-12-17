import { poles } from "./poles";
import { PerspectiveCamera, Vector3 } from "three";
import { framing } from "./framing";
import { describe, it, expect } from "vitest";
import {
  dimensions as D,
  conductorTop,
  yigCenterY,
  groundOffset,
  groundWidth,
} from "./dimensions";
import { samplePose, nearestStage, stages, storyEnd } from "./stages";
describe("conceptual apparatus geometry", () => {
  it("keeps opposing circular pole faces clear of the supported waveguide and spheres", () => {
    const upperFace = poles.upper.centerY - poles.upper.length / 2;
    const lowerFace = poles.lower.centerY + poles.lower.length / 2;
    expect(yigCenterY + D.yig.radius).toBeLessThan(upperFace);
    expect(D.waveguide.y - D.waveguide.substrateThickness / 2).toBeGreaterThan(
      lowerFace,
    );
    expect(yigCenterY - D.yig.radius - conductorTop).toBeCloseTo(
      D.yig.clearance,
      12,
    );
  });
  it("places exactly one YIG sphere at the center of this magnet and waveguide", () => {
    expect(D.yig.positionsX).toEqual([0]);
    for (const x of D.yig.positionsX)
      expect(Math.abs(x) + D.yig.radius).toBeLessThan(D.waveguide.length / 2);
    expect(D.yig.z).toBe(0);
  });
  it("preserves insulating gaps on both sides of the center conductor", () => {
    expect(
      groundOffset - groundWidth / 2 - D.waveguide.centerWidth / 2,
    ).toBeCloseTo(D.waveguide.insulatingGap, 12);
    expect(groundOffset + groundWidth / 2).toBeCloseTo(
      D.waveguide.depth / 2,
      12,
    );
  });
});
describe("reversible camera with return to the instruments", () => {
  it("moves closer for the YIG view and opens the actual assembly for the exploded stage", () => {
    const distance = (p: number) => {
      const pose = samplePose(p);
      return Math.hypot(...pose.camera.map((v, i) => v - pose.target[i]!));
    };
    expect(distance(stages[4].progress)).toBeLessThan(
      distance(stages[0].progress) / 3,
    );
    expect(samplePose(stages[3].progress).explode).toBeGreaterThan(
      samplePose(stages[2].progress).explode,
    );
    expect(samplePose(1).effects).toBe(1);
  });
  it("has continuous poses at each interior keyframe and returns identical states when reversed", () => {
    for (const item of stages.slice(1, -1)) {
      const a = samplePose(item.progress - 0.00001),
        b = samplePose(item.progress + 0.00001);
      expect(
        Math.hypot(...a.camera.map((v, i) => v - b.camera[i]!)),
      ).toBeLessThan(0.001);
      expect(Math.abs(a.explode - b.explode)).toBeLessThan(0.001);
    }
    const forward = stages.map((stage) => samplePose(stage.progress));
    const reversed = [...stages]
      .reverse()
      .map((stage) => samplePose(stage.progress))
      .reverse();
    expect(reversed).toEqual(forward);
  });
  it("returns to the exact opening arrangement after the theory scene", () => {
    expect(samplePose(storyEnd)).toEqual(samplePose(0));
    expect(samplePose(1).effects).toBe(1);
    expect(samplePose(storyEnd).effects).toBe(0);
    expect(samplePose(storyEnd).explode).toBe(0);
  });
  it("handles invalid/out-of-range progress and maps all seven stops without skipping", () => {
    expect(samplePose(-1)).toEqual(samplePose(0));
    expect(samplePose(NaN)).toEqual(samplePose(0));
    expect(samplePose(2)).toEqual(samplePose(storyEnd));
    expect(stages.map((stage) => nearestStage(stage.progress))).toEqual([
      0, 1, 2, 3, 4, 5, 6,
    ]);
  });
});

describe("cinematic framing", () => {
  it("projects the real target to the editorial side on desktop and the center on portrait/orbit views", () => {
    const pose = samplePose(0);
    for (const [width, height, exploring] of [
      [1440, 900, false],
      [390, 844, false],
      [1440, 900, true],
    ] as const) {
      const camera = new PerspectiveCamera(pose.fov, width / height, 0.025, 70);
      camera.position.set(...pose.camera);
      camera.lookAt(new Vector3(...pose.target));
      const frame = framing(pose, width, height, exploring);
      camera.setViewOffset(
        width,
        height,
        frame.offsetX,
        frame.offsetY,
        width,
        height,
      );
      camera.updateMatrixWorld(true);
      const point = new Vector3(...pose.target).project(camera);
      const screenX = (point.x + 1) / 2;
      if (width === 1440 && !exploring) expect(screenX).toBeGreaterThan(0.55);
      else expect(screenX).toBeCloseTo(0.5, 10);
      expect(point.y).toBeGreaterThan(-0.2);
      expect(point.y).toBeLessThan(0.2);
    }
  });
});
