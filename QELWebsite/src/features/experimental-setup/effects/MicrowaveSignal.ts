import {
  Color,
  Float32BufferAttribute,
  Group,
  Mesh,
  ShaderMaterial,
  TubeGeometry,
} from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { microwaveSignalRoute } from "../config/transmission";
import type { SceneRuntime } from "../config/stages";

const fade = (a: number, b: number, value: number) => {
  const t = Math.max(0, Math.min(1, (value - a) / (b - a)));
  return t * t * (3 - 2 * t);
};
function pulseMaterial(soft: boolean, length: number) {
  return new ShaderMaterial({
    transparent: true,
    depthWrite: false,
    toneMapped: false,
    uniforms: {
      travel: { value: 0 },
      strength: { value: 0 },
      totalLength: { value: length },
      color: { value: new Color("#dcfffc") },
    },
    vertexShader: `
      attribute float routeDistance;
      varying float vDistance;
      varying vec3 vNormal;
      varying vec3 vView;
      void main() {
        vDistance = routeDistance;
        vec4 view = modelViewMatrix * vec4(position, 1.0);
        vNormal = normalMatrix * normal;
        vView = -view.xyz;
        gl_Position = projectionMatrix * view;
      }`,
    fragmentShader: `
      uniform float travel;
      uniform float strength;
      uniform float totalLength;
      uniform vec3 color;
      varying float vDistance;
      varying vec3 vNormal;
      varying vec3 vView;
      void main() {
        // Three finite packets share one arc-length coordinate across all joints.
        float behind = fract((travel - vDistance / totalLength) * 3.0) * totalLength / 3.0;
        float packet = exp(-behind / 0.42) * smoothstep(0.0, 0.06, behind);
        float facing = max(dot(normalize(vNormal), normalize(vView)), 0.0);
        float edge = ${soft ? "pow(facing, 3.0)" : "0.7 + 0.3 * facing"};
        float opacity = ${soft ? "packet * 0.3" : "packet * 1.16"};
        gl_FragColor = vec4(color, strength * opacity * edge);
        #include <colorspace_fragment>
      }`,
  });
}
/** Qualitative left-to-right signal transport on the actual microwave path. */
export class MicrowaveSignal {
  readonly group = new Group();
  readonly route = microwaveSignalRoute();
  readonly length = this.route.reduce(
    (sum, part) => sum + part.curve.getLength(),
    0,
  );
  private core = pulseMaterial(false, this.length);
  private glow = pulseMaterial(true, this.length);
  private geometry = this.build(false);
  private glowGeometry = this.build(true);
  constructor() {
    this.group.name = "left-to-right-microwave-signal";
    this.group.add(
      new Mesh(this.glowGeometry, this.glow),
      new Mesh(this.geometry, this.core),
    );
    this.group.visible = false;
  }
  private build(soft: boolean) {
    let offset = 0;
    const parts = this.route.map((part) => {
      const length = part.curve.getLength();
      const geometry = new TubeGeometry(
        part.curve,
        Math.max(8, Math.ceil(length * 32)),
        soft ? part.glowRadius : part.coreRadius,
        12,
        false,
      );
      const uv = geometry.getAttribute("uv");
      geometry.setAttribute(
        "routeDistance",
        new Float32BufferAttribute(
          Array.from(
            { length: uv.count },
            (_, i) => offset + uv.getX(i) * length,
          ),
          1,
        ),
      );
      offset += length;
      return geometry;
    });
    const merged = mergeGeometries(parts)!;
    parts.forEach((part) => part.dispose());
    return merged;
  }
  setAppearance(appearance: "light" | "dark") {
    this.core.uniforms.color!.value.set(
      appearance === "light" ? "#177ca5" : "#dcfffc",
    );
    this.glow.uniforms.color!.value.set(
      appearance === "light" ? "#4d9ab8" : "#70f1ed",
    );
  }
  step(runtime: SceneRuntime) {
    const strength =
      fade(0.09, 0.18, runtime.progress) *
      (1 - fade(0.56, 0.7, runtime.progress));
    this.group.visible = strength > 0.002;
    for (const material of [this.core, this.glow]) {
      material.uniforms.strength!.value = strength;
      material.uniforms.travel!.value = runtime.time * 0.11;
    }
  }
  dispose() {
    this.geometry.dispose();
    this.glowGeometry.dispose();
    this.core.dispose();
    this.glow.dispose();
  }
}
