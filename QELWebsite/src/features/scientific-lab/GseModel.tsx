import { useMemo, useRef, type ReactNode } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import type { Snapshot } from "./snapshot";

/**
 * 3D version of the GSE diagram on the Understand page (EP-06, Fig. 1D):
 * one planar microstrip that never crosses itself. Three mitered corners
 * C1, C2, C3 meet under the ONE YIG sphere; a left loop joins C1 → C2 and a
 * right loop joins C2 → C3, so neighbouring contacts are one path length L
 * apart. With zero spacing the line touches the sphere once.
 *
 * Display only: every number comes from the solved snapshot. Schematic, not
 * to scale.
 */
type Z = { re: number; im: number };
type P2 = [number, number];
const UP = new THREE.Vector3(0, 1, 0);
const tmpQ = new THREE.Quaternion();
const BOARD_TOP = -0.91;
const TRACE_Y = BOARD_TOP + 0.02;
const A = 2.4; // diagram unit "a" in world units
const Z0 = -1; // shift so the drawing sits centred on the board
const R0 = 0.22 * A; // corner offset from the sphere centre
const SPHERE_R = R0 * 1.2;

/** Same polyline as meander() in GseExperience, in units of a. */
function meander(points: 1 | 3) {
  const p = (x: number, z: number): P2 => [x * A, z * A + Z0];
  const start = p(-2.2, -1.15),
    end = p(2.2, -1.15);
  if (points === 1) {
    const c = p(0, 0.22);
    return { pts: [start, c, end], corners: [c], loops: [] as P2[] };
  }
  const c1 = p(-0.22, 0),
    c2 = p(0, 0.22),
    c3 = p(0.22, 0);
  return {
    pts: [
      start,
      c1,
      p(-2, 1.1),
      p(-1.1, 2.1),
      c2,
      p(1.1, 2.1),
      p(2, 1.1),
      c3,
      end,
    ],
    corners: [c1, c2, c3],
    loops: [p(-1.35, 1.25), p(1.35, 1.25)],
  };
}

function Arrow({
  from,
  to,
  color,
  radius,
}: {
  from: THREE.Vector3;
  to: THREE.Vector3;
  color: THREE.ColorRepresentation;
  radius: number;
}) {
  const dir = to.clone().sub(from);
  const len = dir.length();
  if (len < 1e-4) return null;
  const head = Math.min(len * 0.45, radius * 5);
  const q = new THREE.Quaternion().setFromUnitVectors(
    UP,
    dir.clone().normalize(),
  );
  const shaft = from
    .clone()
    .add(dir.clone().multiplyScalar((len - head) / (2 * len)));
  const tip = from
    .clone()
    .add(dir.clone().multiplyScalar((len - head / 2) / len));
  return (
    <group>
      <mesh position={shaft} quaternion={q}>
        <cylinderGeometry args={[radius, radius, len - head, 12]} />
        <meshStandardMaterial color={color} roughness={0.35} metalness={0.2} />
      </mesh>
      <mesh position={tip} quaternion={q}>
        <coneGeometry args={[radius * 2.6, head, 18]} />
        <meshStandardMaterial color={color} roughness={0.35} metalness={0.2} />
      </mesh>
    </group>
  );
}

/** Flat microstrip segment between two board points, with a round joint. */
function Segment({ a, b, color }: { a: P2; b: P2; color: string }) {
  const dx = b[0] - a[0],
    dz = b[1] - a[1];
  const len = Math.hypot(dx, dz);
  return (
    <group>
      <mesh
        position={[(a[0] + b[0]) / 2, TRACE_Y, (a[1] + b[1]) / 2]}
        rotation={[0, -Math.atan2(dz, dx), 0]}
      >
        <boxGeometry args={[len, 0.03, 0.26]} />
        <meshStandardMaterial color={color} metalness={0.85} roughness={0.28} />
      </mesh>
      <mesh position={[b[0], TRACE_Y, b[1]]}>
        <cylinderGeometry args={[0.13, 0.13, 0.03, 20]} />
        <meshStandardMaterial color={color} metalness={0.85} roughness={0.28} />
      </mesh>
    </group>
  );
}

function Sma({ at, toward, light }: { at: P2; toward: P2; light: boolean }) {
  const angle = -Math.atan2(at[1] - toward[1], at[0] - toward[0]);
  return (
    <group position={[at[0], TRACE_Y + 0.13, at[1]]} rotation={[0, angle, 0]}>
      <mesh position={[0.28, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
        <cylinderGeometry args={[0.15, 0.15, 0.5, 20]} />
        <meshStandardMaterial
          color={light ? "#c4953f" : "#e6bd6a"}
          metalness={0.9}
          roughness={0.25}
        />
      </mesh>
      <mesh>
        <boxGeometry args={[0.14, 0.4, 0.4]} />
        <meshStandardMaterial
          color={light ? "#b9b2a6" : "#9aa7b2"}
          metalness={0.8}
          roughness={0.3}
        />
      </mesh>
    </group>
  );
}

export function GseModel({
  snapshot,
  light,
  playing,
  modeLabel,
  inLabel,
  outLabel,
  loopLabel,
  renderLabel,
}: {
  snapshot: Snapshot;
  light: boolean;
  playing: boolean;
  modeLabel: string;
  inLabel: string;
  outLabel: string;
  loopLabel: string | null;
  renderLabel: (
    text: string,
    position: [number, number, number],
    key: string,
  ) => ReactNode;
}) {
  const xs = snapshot.bodies
    .filter((b) => b.kind === "coupling")
    .map((b) => b.position[0]);
  const merged =
    xs.length < 3 || xs.every((x) => Math.abs(x - (xs[0] ?? 0)) < 1e-6);
  const geo = useMemo(() => meander(merged ? 1 : 3), [merged]);
  const local = useMemo(
    () =>
      [0, 1, 2].map((i) => {
        const f = snapshot.fields.find((x) => x.id === `localphase${i}`);
        const z = (f?.amplitudes[0] ?? { re: 1, im: 0 }) as Z;
        return Math.atan2(z.im, z.re);
      }),
    [snapshot],
  );
  // cumulative length along the line, for the travelling microwave pulses
  const track = useMemo(() => {
    const segs = geo.pts.slice(1).map((b, i) => {
      const a = geo.pts[i]!;
      return { a, b, len: Math.hypot(b[0] - a[0], b[1] - a[1]) };
    });
    return { segs, total: segs.reduce((s, x) => s + x.len, 0) };
  }, [geo]);
  const at = (u: number): P2 => {
    let s = u * track.total;
    for (const g of track.segs) {
      if (s <= g.len)
        return [
          g.a[0] + ((g.b[0] - g.a[0]) * s) / g.len,
          g.a[1] + ((g.b[1] - g.a[1]) * s) / g.len,
        ];
      s -= g.len;
    }
    return geo.pts[geo.pts.length - 1]!;
  };

  const chain = useMemo(() => {
    const base = new THREE.Vector3(0, BOARD_TOP + 0.005, 3.1 * A * 0.5 + 0.2);
    const raw = [0, 1, 2]
      .map((i) => snapshot.fields.find((x) => x.id === `phasor${i}`))
      .filter(Boolean)
      .map((f) => {
        const [a, b] = f!.positions;
        return [
          { re: a![0] + 1.5, im: a![1] - 0.6 },
          { re: b![0] + 1.5, im: b![1] - 0.6 },
        ] as const;
      });
    const reach = Math.max(1, ...raw.map(([, e]) => Math.hypot(e.re, e.im)));
    const s = 0.75 / reach;
    const P = (z: Z) =>
      new THREE.Vector3(base.x + z.re * s, base.y + 0.03, base.z - z.im * s);
    let sum: readonly [THREE.Vector3, THREE.Vector3] | null = null;
    if (raw.length) {
      const a = P({ re: 0, im: 0 }),
        b = P(raw[raw.length - 1]![1]);
      const d = b.clone().sub(a),
        n = new THREE.Vector3(-d.z, 0, d.x);
      if (n.lengthSq() > 1e-8) n.normalize().multiplyScalar(0.1);
      sum = [a.add(n), b.add(n)] as const;
    }
    return {
      base,
      radius: 0.85,
      parts: raw.map(([a, b]) => [P(a), P(b)] as const),
      sum,
    };
  }, [snapshot]);

  const spin = useRef<THREE.Group>(null);
  const ripples = useRef<THREE.Group>(null);
  const pulses = useRef<THREE.Group>(null);
  const clock = useRef(0);
  useFrame((_, dt) => {
    if (playing) clock.current += Math.min(dt, 0.1) * 2.2;
    const t = clock.current;
    if (spin.current) {
      const tilt = new THREE.Vector3(
        Math.sin(0.45) * Math.cos(t),
        Math.cos(0.45),
        Math.sin(0.45) * Math.sin(t),
      );
      spin.current.quaternion.copy(tmpQ.setFromUnitVectors(UP, tilt));
    }
    ripples.current?.children.forEach((ring, i) => {
      const u = ((((t - (local[i] ?? 0)) / (2 * Math.PI)) % 1) + 1) % 1;
      ring.scale.setScalar(0.5 + u * 1.4);
      ((ring as THREE.Mesh).material as THREE.MeshBasicMaterial).opacity =
        (1 - u) * 0.9;
    });
    pulses.current?.children.forEach((bead, i) => {
      const [x, z] = at((t * 0.05 + i / 4) % 1);
      bead.position.set(x, TRACE_Y + 0.08, z);
    });
  });

  const copper = light ? "#b07a3c" : "#e2b36a";
  const board = light ? "#d8ccb4" : "#17303c";
  const yig = light ? "#c9a640" : "#e7c867";
  const spinColor = light ? "#8a3f12" : "#fff1c9";
  const glow = light ? "#2a7f76" : "#75d6c2";
  const pulse = light ? "#1f6d66" : "#9ff5e3";
  const ringFloor = light ? "#cdbfa8" : "#2a4b5c";
  const sumColor = light ? "#9b4f22" : "#ffcf86";
  const partColors = light
    ? ["#2a7f76", "#5d58a8", "#b0742a"]
    : ["#75d6c2", "#b4a6ff", "#f0c67c"];
  const sphereY = TRACE_Y + 0.02 + SPHERE_R;
  const first = geo.pts[0]!,
    last = geo.pts[geo.pts.length - 1]!;

  return (
    <group>
      <mesh position={[0, BOARD_TOP - 0.07, 0.4]}>
        <boxGeometry args={[13, 0.14, 8.2]} />
        <meshStandardMaterial color={board} roughness={0.8} />
      </mesh>

      {/* the one microstrip line + ports */}
      {geo.pts.slice(1).map((b, i) => (
        <Segment key={i} a={geo.pts[i]!} b={b} color={copper} />
      ))}
      <Sma at={first} toward={geo.pts[1]!} light={light} />
      <Sma at={last} toward={geo.pts[geo.pts.length - 2]!} light={light} />
      <group ref={pulses}>
        {[0, 1, 2, 3].map((i) => (
          <mesh key={i}>
            <sphereGeometry args={[0.09, 14, 14]} />
            <meshBasicMaterial color={pulse} />
          </mesh>
        ))}
      </group>

      {/* contacts under the sphere: glow + phase-delayed ripple */}
      {geo.corners.map(([x, z], i) => (
        <mesh
          key={`g${i}`}
          position={[x, TRACE_Y + 0.02, z]}
          rotation={[-Math.PI / 2, 0, 0]}
        >
          <circleGeometry args={[0.2, 28]} />
          <meshBasicMaterial
            color={glow}
            transparent
            opacity={light ? 0.5 : 0.65}
            depthWrite={false}
          />
        </mesh>
      ))}
      <group ref={ripples}>
        {geo.corners.map(([x, z], i) => (
          <mesh
            key={`r${i}`}
            position={[x, TRACE_Y + 0.025, z]}
            rotation={[-Math.PI / 2, 0, 0]}
          >
            <ringGeometry args={[0.18, 0.24, 36]} />
            <meshBasicMaterial
              color={glow}
              transparent
              depthWrite={false}
              side={THREE.DoubleSide}
            />
          </mesh>
        ))}
      </group>

      {/* the ONE YIG sphere and its collective spin */}
      <mesh position={[0, sphereY, Z0]}>
        <sphereGeometry args={[SPHERE_R, 48, 32]} />
        <meshPhysicalMaterial
          color={yig}
          emissive={yig}
          emissiveIntensity={light ? 0.06 : 0.22}
          roughness={0.15}
          clearcoat={1}
          transparent
          opacity={0.72}
        />
      </mesh>
      <mesh position={[0, sphereY, Z0]}>
        <sphereGeometry args={[SPHERE_R * 1.55, 32, 24]} />
        <meshBasicMaterial
          color={yig}
          transparent
          opacity={light ? 0.08 : 0.12}
          depthWrite={false}
        />
      </mesh>
      <group ref={spin} position={[0, sphereY, Z0]}>
        <mesh position={[0, 0.45, 0]}>
          <cylinderGeometry args={[0.04, 0.04, 0.9, 10]} />
          <meshStandardMaterial color={spinColor} />
        </mesh>
        <mesh position={[0, 0.98, 0]}>
          <coneGeometry args={[0.11, 0.2, 16]} />
          <meshStandardMaterial color={spinColor} />
        </mesh>
      </group>

      {/* phasor sum */}
      <mesh position={chain.base} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[chain.radius - 0.02, chain.radius, 64]} />
        <meshBasicMaterial color={ringFloor} side={THREE.DoubleSide} />
      </mesh>
      {chain.parts.map(([a, b], i) => (
        <Arrow
          key={`p${i}`}
          from={a}
          to={b}
          color={partColors[i % 3]!}
          radius={0.022}
        />
      ))}
      {chain.sum && (
        <Arrow
          from={chain.sum[0]}
          to={chain.sum[1]}
          color={sumColor}
          radius={0.034}
        />
      )}

      {renderLabel(modeLabel, [0, sphereY + 1.5, Z0], "mode")}
      {renderLabel(
        inLabel,
        [first[0] + 0.4, TRACE_Y + 0.55, first[1] - 0.35],
        "in",
      )}
      {renderLabel(
        outLabel,
        [last[0] - 0.4, TRACE_Y + 0.55, last[1] - 0.35],
        "out",
      )}
      {geo.corners.length === 3 &&
        geo.corners.map(([x, z], i) =>
          renderLabel(
            String(i + 1),
            [x + (i - 1) * 0.55, TRACE_Y + 0.35, z + (i === 1 ? 1.05 : 0)],
            `c${i}`,
          ),
        )}
      {loopLabel &&
        geo.loops.map(([x, z], i) =>
          renderLabel(loopLabel, [x, TRACE_Y + 0.3, z], `l${i}`),
        )}
    </group>
  );
}
