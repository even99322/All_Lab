import { useEffect, useLayoutEffect, useMemo, useRef } from "react";
import type { RefObject } from "react";
import { useFrame } from "@react-three/fiber";
import {
  InstancedMesh,
  Matrix4,
  MeshBasicMaterial,
  MeshStandardMaterial,
} from "three";
import {
  equipmentSizes,
  type EquipmentId,
  type EquipmentKind,
} from "../config/equipment";
import { instrumentOverviewOpacity } from "../config/instruments";
import type { SceneRuntime } from "../config/stages";
import type { SceneResources } from "../resources";
import { equipmentPanel } from "./equipmentPanels";

function Instances({
  resources,
  material,
  points,
  scale,
  rotate = false,
}: {
  resources: SceneResources;
  material: MeshStandardMaterial | MeshBasicMaterial;
  points: [number, number, number][];
  scale: [number, number, number];
  rotate?: boolean;
}) {
  const ref = useRef<InstancedMesh>(null);
  useLayoutEffect(() => {
    const m = new Matrix4(),
      r = new Matrix4();
    if (rotate) r.makeRotationX(Math.PI / 2);
    points.forEach((point, i) => {
      m.makeScale(...scale);
      if (rotate) m.premultiply(r);
      m.setPosition(...point);
      ref.current?.setMatrixAt(i, m);
    });
    if (ref.current) ref.current.instanceMatrix.needsUpdate = true;
  }, [points, scale, rotate]);
  return (
    <instancedMesh
      ref={ref}
      args={[
        rotate ? resources.geometry.cylinder : resources.geometry.box,
        material,
        points.length,
      ]}
      castShadow
    />
  );
}
export function BenchInstrument({
  kind,
  id,
  resources,
  runtime,
}: {
  kind: Exclude<EquipmentKind, "electromagnet" | "computer">;
  id: EquipmentId;
  resources: SceneResources;
  runtime?: RefObject<SceneRuntime>;
}) {
  const [w, h, d] = equipmentSizes[kind],
    z = d / 2;
  const own = useMemo(() => {
    const panel = equipmentPanel(kind);
    const body = new MeshStandardMaterial({
      color:
        kind === "vna" || kind === "dc"
          ? "#637f9d"
          : kind === "quantum-controller" || kind === "rf-source"
            ? "#d4d7d8"
            : "#373f48",
      metalness: 0.4,
      roughness: 0.4,
      transparent: true,
    });
    const dark = new MeshStandardMaterial({
      color: "#141c24",
      metalness: 0.32,
      roughness: 0.65,
      transparent: true,
    });
    const metal = resources.materials.aluminum.clone(),
      gold = resources.materials.gold.clone();
    const face = new MeshBasicMaterial({
      map: panel.texture,
      toneMapped: false,
      transparent: true,
    });
    const led = new MeshBasicMaterial({
      color: "#a6d76c",
      toneMapped: false,
      transparent: true,
    });
    return {
      panel,
      body,
      dark,
      metal,
      gold,
      face,
      led,
      materials: [body, dark, metal, gold, face, led],
      dispose() {
        panel.dispose();
        this.materials.forEach((m) => m.dispose());
      },
    };
  }, [kind, resources]);
  useEffect(() => () => own.dispose(), [own]);
  useFrame(() => {
    if (!runtime) return;
    const alpha = instrumentOverviewOpacity(runtime.current.progress);
    own.materials.forEach((m) => {
      m.opacity = alpha;
      m.depthWrite = alpha > 0.85;
    });
  });
  const ports = useMemo<[number, number, number][]>(() => {
    if (kind === "quantum-controller")
      return Array.from({ length: 32 }, (_, i) => [
        ((96 + (i % 8) * 157 + 13) / 1536) * w - w / 2,
        h / 2 - ((182 + Math.floor(i / 8) * 105 + 20) / 640) * h,
        z + 0.065,
      ]);
    if (kind === "vna")
      return [-1.34, -0.45, 0.45, 1.34].map((x) => [x, -1.08, z + 0.1]);
    if (kind === "dc")
      return [0.6, 0.8].flatMap((x) =>
        [-1, 1].map(
          (sign) => [x, sign * 0.1, z + 0.055] as [number, number, number],
        ),
      );
    if (kind === "rf-source") return [[w * 0.28, -h * 0.1, -z - 0.1]];
    return [[w * 0.38, -h * 0.32, z + 0.09]];
  }, [kind, w, h, z]);
  const vents = useMemo<[number, number, number][]>(
    () =>
      [-1, 1].flatMap((sign) =>
        Array.from(
          { length: 12 },
          (_, i) =>
            [sign * (w / 2 + 0.009), -h * 0.2 + i * h * 0.028, 0] as [
              number,
              number,
              number,
            ],
        ),
      ),
    [w, h],
  );
  const bolts = useMemo<[number, number, number][]>(
    () =>
      [-1, 1].flatMap((x) =>
        [-1, 1].map(
          (y) =>
            [x * (w / 2 - 0.08), y * (h / 2 - 0.075), z + 0.015] as [
              number,
              number,
              number,
            ],
        ),
      ),
    [w, h, z],
  );
  const G = resources.geometry;
  return (
    <group name={"equipment-model-" + id}>
      <mesh
        geometry={G.box}
        material={own.body}
        scale={[w, h, d]}
        castShadow
        receiveShadow
      />
      <mesh
        geometry={G.floorPlane}
        material={own.face}
        position={[0, 0, z + 0.006]}
        scale={[w - 0.075, h - 0.04, 1]}
      />
      <Instances
        resources={resources}
        material={own.dark}
        points={vents}
        scale={[0.018, h * 0.011, d * 0.58]}
      />
      <Instances
        resources={resources}
        material={own.dark}
        points={bolts}
        scale={[0.027, 0.008, 0.027]}
        rotate
      />
      <Instances
        resources={resources}
        material={own.gold}
        points={ports}
        scale={[
          kind === "vna" ? 0.105 : 0.065,
          0.14,
          kind === "vna" ? 0.105 : 0.065,
        ]}
        rotate
      />
      <Instances
        resources={resources}
        material={own.dark}
        points={ports.map(([x, y, pz]) => [
          x,
          y,
          pz + (kind === "rf-source" ? -0.08 : 0.08),
        ])}
        scale={[0.035, 0.01, 0.035]}
        rotate
      />
      {[-1, 1].flatMap((x) =>
        [-1, 1].map((pz) => (
          <mesh
            key={x + ":" + pz}
            geometry={G.box}
            material={own.dark}
            position={[x * w * 0.38, -h / 2 - 0.045, pz * d * 0.32]}
            scale={[0.22, 0.09, 0.35]}
            castShadow
          />
        )),
      )}
      {(kind === "vna" ||
        kind === "rf-source" ||
        kind === "quantum-controller") &&
        [-1, 1].map((sign) => (
          <group key={sign} position={[sign * (w / 2 + 0.08), 0, z - 0.06]}>
            <mesh
              geometry={G.box}
              material={own.body}
              scale={[0.12, h * 0.91, 0.22]}
            />
            {[-1, 1].map((y) => (
              <mesh
                key={y}
                geometry={G.box}
                material={own.body}
                position={[-sign * 0.12, y * h * 0.4, 0]}
                scale={[0.3, 0.12, 0.22]}
              />
            ))}
          </group>
        ))}
      {(kind === "spectrum-analyzer" || kind === "rf-generator") && (
        <mesh
          geometry={G.cylinder}
          material={own.dark}
          position={[w * 0.2, -h * 0.17, z + 0.07]}
          rotation={[Math.PI / 2, 0, 0]}
          scale={[0.24, 0.17, 0.24]}
        />
      )}
      {kind === "rf-source" &&
        Array.from({ length: 5 }, (_, i) => (
          <mesh
            key={i}
            geometry={G.box}
            material={i === 0 || i === 4 ? own.led : own.body}
            position={[-w * 0.4 + i * w * 0.1, -h * 0.1, z + 0.025]}
            scale={[0.13, 0.042, 0.02]}
          />
        ))}
      <mesh
        geometry={G.box}
        material={own.dark}
        position={[w * 0.27, 0, -z - 0.015]}
        scale={[w * 0.24, h * 0.28, 0.026]}
      />
    </group>
  );
}
