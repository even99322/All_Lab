import {
  CatmullRomCurve3,
  Color,
  type BufferGeometry,
  Group,
  Mesh,
  MeshBasicMaterial,
  ShaderMaterial,
  TubeGeometry,
  Vector3,
} from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { dimensions as D } from "../config/dimensions";
import { poles } from "../config/poles";
import { samplePose, type SceneRuntime } from "../config/stages";
import type { SceneResources } from "../resources";

const smooth = (start: number, end: number, value: number) => {
  const t = Math.max(0, Math.min(1, (value - start) / (end - start)));
  return t * t * (3 - 2 * t);
};
const vertexShader = `
  uniform float widen;
  varying vec2 vUv;
  varying vec3 vNormal;
  varying vec3 vView;
  void main() {
    vUv = uv;
    vec4 view = modelViewMatrix * vec4(position + normal * widen, 1.0);
    vNormal = normalMatrix * normal;
    vView = -view.xyz;
    gl_Position = projectionMatrix * view;
  }`;
function filament(color: string, opacity: number, soft: boolean) {
  return new ShaderMaterial({
    transparent: true,
    depthWrite: false,
    toneMapped: false,
    uniforms: {
      color: { value: new Color(color) },
      strength: { value: 0 },
      opacity: { value: opacity },
      widen: { value: 0 },
    },
    vertexShader,
    fragmentShader: `
      uniform vec3 color;
      uniform float strength;
      uniform float opacity;
      varying vec2 vUv;
      varying vec3 vNormal;
      varying vec3 vView;
      void main() {
        float tip = smoothstep(0.0, 0.075, vUv.x) * (1.0 - smoothstep(0.925, 1.0, vUv.x));
        float facing = max(dot(normalize(vNormal), normalize(vView)), 0.0);
        float center = ${soft ? "pow(facing, 2.8)" : "0.7 + 0.3 * facing"};
        float light = 0.58 + 0.42 * pow(max(sin(3.14159265 * vUv.x), 0.0), 0.7);
        gl_FragColor = vec4(color * light, opacity * strength * tip * center);
        #include <colorspace_fragment>
      }`,
  });
}
/** A quiet, qualitative pole-gap field, with a fine core and soft edge light. */
export class BiasField {
  group = new Group();
  readonly lineCount = 9;
  private core = filament("#b9f2ee", 0.86, false);
  private glow = filament("#61d4d3", 0.25, true);
  private rim = new MeshBasicMaterial({
    color: "#8cdfda",
    transparent: true,
    opacity: 0,
    depthWrite: false,
  });
  private geometry: BufferGeometry;
  private glowGeometry: BufferGeometry;
  private rimOpacity = 0.3;
  constructor(resources: SceneResources) {
    this.group.name = "Pole-gap-static-magnetic-field";
    const seeds = [
      { radius: 0, angle: 0, spread: 0 },
      ...Array.from({ length: 4 }, (_, i) => ({
        radius: D.pole.radius * 0.36,
        angle: ((i + 0.5) * Math.PI) / 2,
        spread: 0.025,
      })),
      ...Array.from({ length: 4 }, (_, i) => ({
        radius: D.pole.radius * 0.88,
        angle: ((i + 0.5) * Math.PI) / 2,
        spread: 0.46,
      })),
    ];
    const curves = seeds.map(
      ({ radius, angle, spread }) =>
        new CatmullRomCurve3(
          Array.from({ length: 25 }, (_, i) => {
            const t = i / 24;
            const radial = radius + Math.sin(Math.PI * t) ** 2 * spread;
            return new Vector3(
              radial * Math.cos(angle),
              1 - 2 * t,
              radial * Math.sin(angle),
            );
          }),
        ),
    );
    const merge = (radius: number) => {
      const parts = curves.map(
        (curve) => new TubeGeometry(curve, 80, radius, 8, false),
      );
      const result = mergeGeometries(parts)!;
      parts.forEach((part) => part.dispose());
      return result;
    };
    this.geometry = merge(0.0038);
    this.glowGeometry = merge(0.022);
    const glow = new Mesh(this.glowGeometry, this.glow);
    const lines = new Mesh(this.geometry, this.core);
    lines.name = "Magnetic-field-lines";
    this.group.add(glow, lines);
    for (const side of [-1, 1]) {
      const rim = new Mesh(resources.geometry.fieldRing, this.rim);
      rim.rotation.x = Math.PI / 2;
      rim.position.y = side * 0.992;
      rim.scale.setScalar(D.pole.radius * 0.9);
      this.group.add(rim);
    }
    this.group.visible = false;
  }
  setViewport(width: number, height: number) {
    const compact = Math.min(width, height) < 700;
    this.core.uniforms.widen!.value = compact ? 0.0065 : 0;
    this.glow.uniforms.widen!.value = compact ? 0.01 : 0;
  }

  setAppearance(appearance: "light" | "dark") {
    const light = appearance === "light";
    this.core.uniforms.color!.value.set(light ? "#347a85" : "#b9f2ee");
    this.glow.uniforms.color!.value.set(light ? "#529faa" : "#61d4d3");
    this.rim.color.set(light ? "#408b95" : "#8cdfda");
    this.rimOpacity = light ? 0.18 : 0.3;
  }
  step(runtime: SceneRuntime) {
    const strength =
      smooth(0.09, 0.18, runtime.progress) *
      (1 - smooth(0.56, 0.7, runtime.progress));
    this.group.visible = strength > 0.002;
    if (!this.group.visible) return;
    const pose = samplePose(runtime.progress);
    const upperFace =
      poles.upper.centerY +
      pose.explode * D.pole.explodedTravel -
      poles.upper.length / 2;
    const lowerFace =
      poles.lower.centerY -
      pose.explode * D.pole.explodedTravel +
      poles.lower.length / 2;
    this.group.position.y = (upperFace + lowerFace) / 2;
    this.group.scale.y = (upperFace - lowerFace) / 2;
    this.core.uniforms.strength!.value = strength;
    this.glow.uniforms.strength!.value = strength;
    this.rim.opacity = strength * this.rimOpacity;
  }
  dispose() {
    this.geometry.dispose();
    this.glowGeometry.dispose();
    this.core.dispose();
    this.glow.dispose();
    this.rim.dispose();
  }
}
