import {
  Group,
  Mesh,
  MeshBasicMaterial,
  Vector3,
  CatmullRomCurve3,
  TubeGeometry,
  type BufferGeometry,
} from "three";
import { quantum as Q } from "../config/quantum";
import {
  samplePose,
  type SceneRuntime,
  type VectorTuple,
} from "../config/stages";
import type { SceneResources } from "../resources";

const COLORS = {
  bar: "#c8aa6a",
  photon: "#4f6f9f",
  magnon: "#c0663a",
  spin: "#f3d2bd",
  coherent: "#5fb0e6",
  dissipative: "#7cc46a",
  loss: "#c9d2dc",
  wave: "#e0604a",
};
const LIGHT: Record<string, string> = {
  "#c8aa6a": "#9c7c40",
  "#4f6f9f": "#1d2d4f",
  "#c0663a": "#a8461e",
  "#f3d2bd": "#fff1e6",
  "#5fb0e6": "#2f86c4",
  "#7cc46a": "#3d7f2e",
  "#c9d2dc": "#2b2f36",
  "#e0604a": "#b8321f",
};

/** Points along a straight segment with a small sinusoidal wiggle (wavy arrow). */
export function wavyPoints(
  start: VectorTuple,
  end: VectorTuple,
  waves = 3,
  amplitude = 0.022,
): VectorTuple[] {
  const a = new Vector3(...start),
    b = new Vector3(...end);
  const dir = b.clone().sub(a);
  const normal = new Vector3(-dir.y, dir.x, 0).normalize();
  const samples = waves * 8;
  const points: VectorTuple[] = [];
  for (let i = 0; i <= samples; i++) {
    const s = i / samples;
    // Taper the wiggle to zero at both ends so arrowheads sit on the axis.
    const w =
      Math.sin(2 * Math.PI * waves * s) * amplitude * Math.sin(Math.PI * s);
    const p = a.clone().addScaledVector(dir, s).addScaledVector(normal, w);
    points.push([p.x, p.y, p.z]);
  }
  return points;
}

/** Quadratic arc from start to end through a control height (for J and Γ). */
function arcPoints(
  start: VectorTuple,
  end: VectorTuple,
  peakY: number,
): VectorTuple[] {
  const points: VectorTuple[] = [];
  for (let i = 0; i <= 16; i++) {
    const s = i / 16;
    const x = start[0] + (end[0] - start[0]) * s;
    const base = start[1] + (end[1] - start[1]) * s;
    const y = base + (peakY - (start[1] + end[1]) / 2) * 4 * s * (1 - s);
    points.push([x, y, start[2]]);
  }
  return points;
}

/**
 * Abstract reference topology of the coupled-mode model: photon mode a and magnon mode m
 * share one traveling wave. Moving arrowheads only indicate exchange routes;
 * they are not solved fields.
 */
export class QuantumModeAnimator {
  group = new Group();
  private geometry: BufferGeometry[] = [];
  private materials: MeshBasicMaterial[] = [];
  private flows: {
    mesh: Mesh;
    curve: CatmullRomCurve3;
    reverse: boolean;
    offset: number;
  }[] = [];
  private point = new Vector3();
  private tangent = new Vector3();
  private up = new Vector3(0, 1, 0);
  constructor(resources: SceneResources) {
    this.group.name = "Reference-photon-magnon-model";
    const [left, right] = Q.reservoir as [VectorTuple, VectorTuple];
    const bus = new Mesh(
      resources.geometry.cube,
      this.material(COLORS.bar, 0.65),
    );
    bus.name = "shared-waveguide";
    bus.position.set((left[0] + right[0]) / 2, left[1], left[2]);
    bus.scale.set(right[0] - left[0], 0.035, 0.09);
    this.group.add(bus);

    const [photon, magnon] = Q.modes as [
      (typeof Q.modes)[number],
      (typeof Q.modes)[number],
    ];
    const a = new Mesh(
      resources.geometry.sphere,
      this.material(COLORS.photon, 0.9),
    );
    a.name = "photon-mode";
    a.position.set(...photon.position);
    a.scale.setScalar(0.13);
    this.group.add(a);
    const m = new Mesh(
      resources.geometry.sphere,
      this.material(COLORS.magnon, 0.9),
    );
    m.name = "magnon-mode";
    m.position.set(...magnon.position);
    m.scale.setScalar(0.13);
    this.group.add(m);
    // Aligned spin arrows symbolize collective precession in m only.
    const [mx, my, mz] = magnon.position;
    for (const dx of [-0.05, 0, 0.05]) {
      const spin = new Mesh(
        resources.geometry.cone,
        this.material(COLORS.spin, 0.9),
      );
      spin.position.set(mx + dx, my + 0.015, mz + 0.12);
      spin.scale.setScalar(0.27);
      spin.rotation.z = -0.3;
      this.group.add(spin);
    }

    const [px, py, pz] = photon.position;
    // J: coherent coupling, one arc above with arrowheads into both modes.
    this.line(
      arcPoints([px + 0.13, py + 0.14, pz], [mx - 0.13, my + 0.14, mz], 1.0),
      COLORS.coherent,
      resources,
      "coherent-J",
      { ends: "both", flow: true },
    );
    // Γ = √(κγ): dissipative coupling through the traveling wave, dashed arc below.
    this.line(
      arcPoints([px + 0.13, py - 0.11, pz], [mx - 0.13, my - 0.11, mz], 0.4),
      COLORS.dissipative,
      resources,
      "dissipative-Gamma",
      { ends: "both", dashed: true },
    );
    // β/α: intrinsic loss, wavy arrows pointing away from the waveguide.
    this.line(
      wavyPoints([px - 0.11, py + 0.08, pz], [px - 0.4, py + 0.34, pz]),
      COLORS.loss,
      resources,
      "photon-intrinsic-beta",
      { ends: "end", fixed: true },
    );
    this.line(
      wavyPoints([mx + 0.11, my + 0.08, mz], [mx + 0.4, my + 0.34, mz]),
      COLORS.loss,
      resources,
      "magnon-intrinsic-alpha",
      { ends: "end", fixed: true },
    );
    // κ/γ: external loss, wavy arrows down into the shared traveling wave.
    this.line(
      wavyPoints(
        [px - 0.06, py - 0.13, pz],
        [px - 0.14, left[1] + 0.03, left[2]],
      ),
      COLORS.loss,
      resources,
      "photon-external-kappa",
      { ends: "end", fixed: true },
    );
    this.line(
      wavyPoints(
        [mx + 0.06, my - 0.13, mz],
        [mx + 0.14, left[1] + 0.03, left[2]],
      ),
      COLORS.loss,
      resources,
      "magnon-external-gamma",
      { ends: "end", fixed: true },
    );
    // Traveling wave on the bar, propagating left to right.
    this.line(
      wavyPoints(
        [left[0] + 0.25, left[1] + 0.045, left[2] + 0.05],
        [left[0] + 0.75, left[1] + 0.045, left[2] + 0.05],
        3,
        0.02,
      ),
      COLORS.wave,
      resources,
      "traveling-wave",
      { ends: "end", fixed: true },
    );
    this.line(
      [
        [left[0] + 0.05, left[1] + 0.03, left[2] + 0.05],
        [right[0] - 0.05, right[1] + 0.03, right[2] + 0.05],
      ],
      COLORS.wave,
      resources,
      "traveling-wave-flow",
      { ends: "none", flow: true, oneWay: true, hidden: true },
    );
    this.group.visible = false;
  }
  private material(color: string, opacity: number) {
    const m = new MeshBasicMaterial({
      color,
      transparent: true,
      opacity,
      depthWrite: false,
    });
    m.userData.color = color;
    m.userData.opacity = opacity;
    this.materials.push(m);
    return m;
  }
  setAppearance(theme: "light" | "dark") {
    for (const m of this.materials)
      m.color.set(
        theme === "light"
          ? (LIGHT[m.userData.color] ?? m.userData.color)
          : m.userData.color,
      );
  }
  private line(
    points: VectorTuple[],
    color: string,
    r: SceneResources,
    name: string,
    options: {
      ends: "both" | "end" | "none";
      flow?: boolean;
      oneWay?: boolean;
      dashed?: boolean;
      fixed?: boolean;
      hidden?: boolean;
    },
  ) {
    const curve = new CatmullRomCurve3(points.map((p) => new Vector3(...p)));
    if (!options.hidden) {
      if (options.dashed) {
        const dashes = 11;
        const holder = new Group();
        holder.name = name;
        for (let i = 0; i < dashes; i++) {
          const from = (i + 0.15) / dashes,
            to = (i + 0.75) / dashes;
          const seg = new CatmullRomCurve3(
            [0, 0.5, 1].map((k) => curve.getPointAt(from + (to - from) * k)),
          );
          const g = new TubeGeometry(seg, 4, 0.005, 6, false);
          this.geometry.push(g);
          holder.add(new Mesh(g, this.material(color, 0.85)));
        }
        holder.userData.start = points[0];
        holder.userData.end = points.at(-1);
        this.group.add(holder);
      } else {
        const g = new TubeGeometry(curve, 48, 0.005, 6, false);
        this.geometry.push(g);
        const tube = new Mesh(g, this.material(color, 0.85));
        tube.name = name;
        tube.userData.start = points[0];
        tube.userData.end = points.at(-1);
        this.group.add(tube);
      }
    }
    const heads: [number, number][] =
      options.ends === "both"
        ? [
            [1, 1],
            [0, -1],
          ]
        : options.ends === "end"
          ? [[1, 1]]
          : [];
    for (const [t, sign] of heads) {
      const head = new Mesh(r.geometry.cone, this.material(color, 0.95));
      head.name = `${name}-arrow${sign < 0 ? "-start" : ""}`;
      head.scale.setScalar(0.55);
      head.position.copy(curve.getPointAt(t));
      // Fixed heads point along the chord so a wavy tangent cannot tilt them.
      const direction = options.fixed
        ? new Vector3(...points.at(-1)!).sub(new Vector3(...points[0]!))
        : curve.getTangentAt(t);
      direction.normalize().multiplyScalar(sign);
      head.userData.outward = direction.clone();
      head.quaternion.setFromUnitVectors(this.up, direction);
      this.group.add(head);
    }
    if (options.flow)
      for (let i = 0; i < 2; i++) {
        const mesh = new Mesh(r.geometry.cone, this.material(color, 0.8));
        mesh.name = `${name}-flow`;
        mesh.scale.setScalar(0.42);
        this.group.add(mesh);
        this.flows.push({
          mesh,
          curve,
          reverse: !options.oneWay && i === 1,
          offset: options.oneWay ? i * 0.5 : 0,
        });
      }
  }
  step(runtime: SceneRuntime) {
    const strength = samplePose(runtime.progress).effects;
    this.group.visible = strength > 0.002;
    if (!this.group.visible) return;
    for (const m of this.materials) m.opacity = m.userData.opacity * strength;
    // Cosmetic loop on wall time; the pose itself depends only on progress.
    for (const flow of this.flows) {
      const t = (runtime.time * 0.14 + flow.offset) % 1;
      const u = flow.reverse ? 1 - t : t;
      flow.curve.getPointAt(u, this.point);
      flow.curve.getTangentAt(u, this.tangent);
      if (flow.reverse) this.tangent.negate();
      flow.mesh.position.copy(this.point);
      flow.mesh.quaternion.setFromUnitVectors(
        this.up,
        this.tangent.normalize(),
      );
    }
  }
  dispose() {
    this.geometry.forEach((g) => g.dispose());
    this.materials.forEach((m) => m.dispose());
  }
}
