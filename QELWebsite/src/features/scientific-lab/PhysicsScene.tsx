import { memo, useEffect, useMemo, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { useI18n } from "../../i18n/useI18n";
import { ScientificSceneCanvas } from "./ScientificSceneCanvas";
import type { Snapshot, FieldPath, Frame, Vec3 } from "./snapshot";
import { GseModel } from "./GseModel";
function SceneLabel({
  text,
  position,
  light,
  labelScale = 4.5,
}: {
  text: string;
  position: Vec3;
  light: boolean;
  labelScale?: number;
}) {
  const map = useMemo(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 1024;
    canvas.height = 144;
    const ctx = canvas.getContext("2d")!;
    ctx.font = "600 64px system-ui, sans-serif";
    const w = Math.min(1000, ctx.measureText(text).width + 64);
    ctx.fillStyle = light ? "rgba(255,252,247,0.82)" : "rgba(8,22,32,0.7)";
    ctx.beginPath();
    ctx.roundRect?.(512 - w / 2, 22, w, 100, 50);
    ctx.fill();
    ctx.fillStyle = light ? "#3c352c" : "#eaf6f3";
    ctx.textAlign = "center";
    ctx.fillText(text, 512, 94);
    const t = new THREE.CanvasTexture(canvas);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 4;
    return t;
  }, [text, light]);
  useEffect(() => () => map.dispose(), [map]);
  return (
    <sprite position={[...position]} scale={[labelScale, labelScale * 0.14, 1]}>
      <planeGeometry args={[1, 1]} />
      <spriteMaterial map={map} transparent depthTest={false} />
    </sprite>
  );
}
const palette = (light: boolean) => ({
  guide: light ? "#cfc0a6" : "#1d4154",
  sphere: light ? "#7cafa4" : "#68c9bd",
  layer0: light ? "#c6a87e" : "#426577",
  layer1: light ? "#90afa4" : "#609d93",
  incident: light ? "#297d75" : "#75d6c2",
  outgoing: light ? "#a75d2d" : "#efbd77",
  field: light ? "#985b32" : "#84ddcb",
  phasor: light ? "#6d5595" : "#baa3ef",
});
/** All sampled phasors already include exp(+ikx). Only exp(−i visual-time) is applied here. */
const WaveFieldRenderer = memo(function WaveFieldRenderer({
  fields,
  gain,
  phaseRate,
  playing,
  light,
  phaseOffset,
}: {
  fields: FieldPath[];
  gain: number;
  phaseRate: number;
  playing: boolean;
  light: boolean;
  phaseOffset: number;
}) {
  const { gl } = useThree();
  const phase = useRef(phaseOffset);
  useEffect(() => {
    phase.current = phaseOffset;
  }, [phaseOffset, fields]);
  const objects = useMemo(
    () =>
      fields.map((f) => {
        const g = new THREE.BufferGeometry();
        g.setAttribute(
          "position",
          new THREE.BufferAttribute(
            new Float32Array(f.positions.length * 3),
            3,
          ),
        );
        g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 30);
        return new THREE.Line(
          g,
          new THREE.LineBasicMaterial({
            color: palette(light)[f.role],
            transparent: true,
            opacity: f.role === "phasor" ? 1 : 0.95,
          }),
        );
      }),
    [fields, light],
  );
  useEffect(
    () => () =>
      objects.forEach((x) => {
        x.geometry.dispose();
        x.material.dispose();
      }),
    [objects],
  );
  useFrame((_, dt) => {
    if (playing) phase.current += Math.min(dt, 0.1) * phaseRate;
    gl.domElement.setAttribute("data-visual-phase", phase.current.toFixed(6));
    const cs = Math.cos(phase.current),
      sn = Math.sin(phase.current);
    objects.forEach((line, i) => {
      const f = fields[i]!,
        a = line.geometry.attributes.position!.array as Float32Array;
      for (let k = 0; k < f.positions.length; k++) {
        const v = f.positions[k]!,
          z = f.amplitudes[k]!;
        a[k * 3] = v[0];
        a[k * 3 + 1] =
          v[1] + (f.role === "phasor" ? 0 : gain * (z.re * cs + z.im * sn));
        a[k * 3 + 2] = v[2];
      }
      line.geometry.attributes.position!.needsUpdate = true;
    });
  });
  return (
    <>
      {objects.map((o, i) => (
        <primitive key={fields[i]!.id} object={o} dispose={null} />
      ))}
    </>
  );
});
/** A/B cells use two instanced meshes and one shared geometry. */
function LayerMaterial({
  snapshot,
  light,
  material,
}: {
  snapshot: Snapshot;
  light: boolean;
  material: number;
}) {
  const ref = useRef<THREE.InstancedMesh>(null);
  const cells = useMemo(
    () =>
      snapshot.bodies.filter(
        (x) => x.kind === "layer" && x.material === material,
      ),
    [snapshot, material],
  );
  useEffect(() => {
    const mesh = ref.current;
    if (!mesh) return;
    const object = new THREE.Object3D();
    cells.forEach((x, i) => {
      object.position.set(...x.position);
      object.scale.set(...x.size);
      object.updateMatrix();
      mesh.setMatrixAt(i, object.matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    mesh.computeBoundingSphere();
  }, [cells]);
  return (
    <instancedMesh ref={ref} args={[undefined, undefined, cells.length]}>
      <boxGeometry args={[1, 1, 1]} />
      <meshStandardMaterial
        color={material === 0 ? palette(light).layer0 : palette(light).layer1}
        roughness={0.32}
        metalness={0.22}
      />
    </instancedMesh>
  );
}
const AlternatingLayers = memo(function AlternatingLayers({
  snapshot,
  light,
}: {
  snapshot: Snapshot;
  light: boolean;
}) {
  return (
    <>
      <LayerMaterial snapshot={snapshot} light={light} material={0} />
      <LayerMaterial snapshot={snapshot} light={light} material={1} />
    </>
  );
});
function Magnetization({
  snapshot,
  frame,
  light,
}: {
  snapshot: Snapshot;
  frame: Frame;
  light: boolean;
}) {
  const m = frame.magnetization;
  const spin = useMemo(() => {
    const arrow = new THREE.ArrowHelper(
      new THREE.Vector3(0, 1, 0),
      new THREE.Vector3(-1.4, 1, 0),
      1.65,
      light ? 0x9b5a2b : 0xefbd77,
      0.23,
      0.12,
    );
    arrow.line.geometry = arrow.line.geometry.clone();
    arrow.cone.geometry = arrow.cone.geometry.clone();
    return arrow;
  }, [light]);
  useEffect(() => {
    if (m) spin.setDirection(new THREE.Vector3(m[0], m[2], -m[1]));
    return () => {};
  }, [spin, m]);
  useEffect(
    () => () => {
      spin.line.geometry.dispose();
      (spin.line.material as THREE.Material).dispose();
      spin.cone.geometry.dispose();
      (spin.cone.material as THREE.Material).dispose();
    },
    [spin],
  );
  const trace = useMemo(() => {
    const points = snapshot.timeline
      .filter((x) => x.magnetization)
      .map((x) => {
        const v = x.magnetization!;
        return new THREE.Vector3(
          -1.4 + 1.65 * v[0],
          1 + 1.65 * v[2],
          -1.65 * v[1],
        );
      });
    if (points.length < 2) return null;
    return new THREE.Line(
      new THREE.BufferGeometry().setFromPoints(points),
      new THREE.LineBasicMaterial({
        color: light ? 0x9b785a : 0x527f7d,
        transparent: true,
        opacity: 0.45,
      }),
    );
  }, [snapshot, light]);
  useEffect(
    () => () => {
      trace?.geometry.dispose();
      trace?.material.dispose();
    },
    [trace],
  );
  if (!m) return null;
  const radius = Math.hypot(m[0], m[1]) * 1.65,
    height = Math.abs(m[2]) * 1.65;
  return (
    <>
      <primitive object={spin} dispose={null} />
      {trace && <primitive object={trace} dispose={null} />}
      <mesh
        position={[-1.4, 1 + (m[2] * 1.65) / 2, 0]}
        scale={[radius, height, radius]}
        rotation={m[2] >= 0 ? [0, 0, Math.PI] : [0, 0, 0]}
      >
        <coneGeometry args={[1, 1, 48, 1, true]} />
        <meshBasicMaterial
          color={palette(light).sphere}
          transparent
          opacity={0.08}
          side={THREE.DoubleSide}
          depthWrite={false}
        />
      </mesh>
    </>
  );
}
function ModalPopulations({ frame, light }: { frame: Frame; light: boolean }) {
  const p = frame.populations;
  if (!p) return null;
  return (
    <>
      {[p[1]!, p[0]!].map((value, i) => (
        <mesh
          key={i}
          position={[i === 0 ? -1.4 : 2.3, -0.8 + value * 0.9, 1.6]}
          scale={[0.65, Math.max(0, value) * 1.8, 0.45]}
        >
          <boxGeometry args={[1, 1, 1]} />
          <meshStandardMaterial
            color={i === 0 ? palette(light).sphere : palette(light).outgoing}
          />
        </mesh>
      ))}
    </>
  );
}
export default function PhysicsScene({
  snapshot,
  frame,
  light,
  playing,
  active,
  cameraRevision,
  section,
  phaseOffset,
  onFailure,
  fallback,
}: {
  snapshot: Snapshot;
  frame?: Frame;
  light: boolean;
  playing: boolean;
  active: boolean;
  cameraRevision: number;
  section: boolean;
  phaseOffset: number;
  onFailure: () => void;
  fallback: React.ReactNode;
}) {
  const colors = palette(light),
    { locale } = useI18n(),
    zh = locale === "zh-TW";
  const localLabel = (value: string) =>
    !zh
      ? value
      : value
          .replace("Port ", "埠 ")
          .replace("ONE collective mode", "單一集體模態")
          .replace("Microwave mode a", "微波模態 a")
          .replace("Magnon mode m", "磁振子模態 m")
          .replace("right plane", "右參考平面")
          .replace("1D periodic TL", "一維週期傳輸線");
  return (
    <ScientificSceneCanvas
      model={snapshot.modelId}
      label={
        zh
          ? `${snapshot.sceneId} 科學 3D 場景；方向鍵旋轉，+ / − 縮放`
          : `${snapshot.sceneId} scientific3D scene; arrows orbit, + / − zoom`
      }
      light={light}
      active={active}
      playing={playing}
      revision={snapshot.configRevision}
      cameraRevision={cameraRevision}
      section={section}
      onFailure={onFailure}
      fallback={fallback}
    >
      <mesh position={[0, -1.1, 0]}>
        <boxGeometry
          args={[
            snapshot.sceneId === "yig" ? 8 : 14,
            0.08,
            snapshot.sceneId === "yig" ? 5 : 8,
          ]}
        />
        <meshStandardMaterial
          color={light ? "#e6ddcc" : "#102734"}
          roughness={0.75}
        />
      </mesh>
      {snapshot.sceneId === "bandgap" && (
        <AlternatingLayers snapshot={snapshot} light={light} />
      )}
      {snapshot.bodies
        .filter((x) => x.kind !== "layer" && snapshot.sceneId !== "gse")
        .map((body, i) => (
          <mesh
            key={`${body.kind}${i}`}
            position={[...body.position]}
            rotation={[0, body.rotationY ?? 0, 0]}
            scale={[...body.size]}
          >
            {body.kind === "sphere" || body.kind === "scatterer" ? (
              <sphereGeometry
                args={[body.kind === "scatterer" ? 1 : 1, 32, 24]}
              />
            ) : body.kind === "coupling" ? (
              <cylinderGeometry args={[0.5, 0.5, 1, 16]} />
            ) : (
              <boxGeometry args={[1, 1, 1]} />
            )}
            {body.kind === "sphere" || body.kind === "scatterer" ? (
              <meshPhysicalMaterial
                color={colors.sphere}
                transparent
                opacity={0.5}
                roughness={0.12}
                metalness={0.12}
                clearcoat={1}
                depthWrite={false}
              />
            ) : (
              <meshStandardMaterial
                color={
                  body.kind === "termination"
                    ? colors.outgoing
                    : body.kind === "coupling"
                      ? colors.outgoing
                      : colors.guide
                }
                roughness={0.3}
                metalness={0.6}
                transparent={body.kind === "cavity"}
                opacity={body.kind === "cavity" ? 0.6 : 1}
              />
            )}
          </mesh>
        ))}
      {snapshot.labels
        .filter(() => snapshot.sceneId !== "gse")
        .map((l, i) => (
          <SceneLabel
            key={`${i}${l.text}`}
            {...l}
            text={localLabel(l.text)}
            light={light}
            labelScale={snapshot.sceneId === "yig" ? 2.8 : 4.5}
          />
        ))}
      {snapshot.sceneId === "gse" && (
        <GseModel
          snapshot={snapshot}
          light={light}
          playing={playing}
          modeLabel={localLabel("ONE collective mode")}
          inLabel={zh ? "輸入" : "in"}
          outLabel={zh ? "輸出" : "out"}
          loopLabel={(() => {
            const x2 = snapshot.labels.find((l) => /^x2=/.test(l.text));
            const mm = x2 ? Number.parseFloat(x2.text.slice(3)) : 0;
            return mm > 0 ? `L = ${mm.toFixed(1)} mm` : null;
          })()}
          renderLabel={(text, position, key) => (
            <SceneLabel
              key={key}
              text={text}
              position={position}
              light={light}
              labelScale={3.6}
            />
          )}
        />
      )}
      <WaveFieldRenderer
        fields={
          snapshot.sceneId === "gse"
            ? [] // GSE phases are drawn by GseModel (crossing ripples + phasor disc)
            : snapshot.fields
        }
        gain={snapshot.displayGain}
        phaseRate={snapshot.phaseRate}
        playing={playing}
        light={light}
        phaseOffset={phaseOffset}
      />
      {snapshot.sceneId === "yig" && (
        <group>
          <mesh position={[-3.2, 1, 0]}>
            <cylinderGeometry args={[0.025, 0.025, 2.4, 12]} />
            <meshStandardMaterial color={colors.outgoing} />
          </mesh>
          <mesh position={[-3.2, 2.3, 0]}>
            <coneGeometry args={[0.12, 0.3, 20]} />
            <meshStandardMaterial color={colors.outgoing} />
          </mesh>
        </group>
      )}
      {frame && (
        <>
          <Magnetization snapshot={snapshot} frame={frame} light={light} />
          <ModalPopulations frame={frame} light={light} />
        </>
      )}
    </ScientificSceneCanvas>
  );
}
