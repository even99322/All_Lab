import {
  AdditiveBlending,
  BufferGeometry,
  Float32BufferAttribute,
  Line,
  LineBasicMaterial,
  MeshBasicMaterial,
  type Group,
} from "three";
import { dimensions as D } from "../config/dimensions";
import { samplePose, type SceneRuntime } from "../config/stages";
export class FieldAnimator {
  waves = Array.from({ length: 3 }, (_, i) => {
    const geometry = new BufferGeometry();
    geometry.setAttribute(
      "position",
      new Float32BufferAttribute(new Float32Array(160 * 3), 3),
    );
    return new Line(
      geometry,
      new LineBasicMaterial({
        color: i === 0 ? "#e9a16f" : i === 1 ? "#78c9a0" : "#86c5e5",
        transparent: true,
        opacity: 0.66,
        blending: AdditiveBlending,
        depthWrite: false,
      }),
    );
  });
  ringMaterial = new MeshBasicMaterial({
    color: "#83d7ee",
    transparent: true,
    opacity: 0.6,
    depthWrite: false,
  });
  step(runtime: SceneRuntime, group: Group | null) {
    if (!group) return;
    const strength = samplePose(runtime.progress).effects;
    group.visible = strength > 0.002;
    if (strength <= 0.002) return;
    const phase = runtime.time * 1.6;
    const spinEnergy = Math.sin(phase / 2) ** 2;
    this.ringMaterial.opacity = strength * (0.24 + spinEnergy * 0.58);
    this.waves.forEach((wave, index) => {
      const position = wave.geometry.attributes.position!;
      for (let i = 0; i < 160; i++) {
        const extent = D.waveguide.length / 2 - 0.09;
        const start = index === 0 ? -extent : index === 1 ? 0.15 : -0.9;
        const end = index === 0 ? -0.15 : index === 1 ? extent : 0.9;
        const x = start + (i / 159) * (end - start);
        const envelope = 0.08 + 0.1 * Math.exp((-x * x) / 1.8);
        position.setXYZ(
          i,
          x,
          0.14 +
            index * 0.025 +
            envelope * Math.sin(x * 6.3 - phase + index * 0.3),
          index * 0.026,
        );
      }
      position.needsUpdate = true;
      wave.geometry.computeBoundingSphere();
      wave.material.opacity = strength * (0.45 + 0.35 * (1 - spinEnergy));
    });
    for (let i = this.waves.length; i < group.children.length; i++) {
      const ring = group.children[i]!;
      ring.rotation.y = phase * 0.38 + i * 0.3;
      ring.rotation.x = 0.4 + Math.sin(phase + i) * 0.13;
    }
    const fieldBar = runtime.annotations.get("fieldEnergy"),
      spinBar = runtime.annotations.get("magnonEnergy");
    if (fieldBar) fieldBar.style.transform = "scaleX(" + (1 - spinEnergy) + ")";
    if (spinBar) spinBar.style.transform = "scaleX(" + spinEnergy + ")";
  }
  dispose() {
    this.waves.forEach((w) => {
      w.geometry.dispose();
      w.material.dispose();
    });
    this.ringMaterial.dispose();
  }
}
