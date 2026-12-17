import { useEffect, useMemo, useRef } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Group, PerspectiveCamera, Vector3 } from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import {
  createResources,
  type SceneResources,
} from "../experimental-setup/resources";
import {
  Electromagnet,
  PoleTips,
} from "../experimental-setup/geometry/Electromagnet";
import { SupportFrame } from "../experimental-setup/geometry/SupportFrame";
import { SampleRod } from "../experimental-setup/geometry/SampleHolder";
import {
  dimensions as D,
  yigCenterY,
} from "../experimental-setup/config/dimensions";
import { mounting as M } from "../experimental-setup/config/mounting";
import { poles } from "../experimental-setup/config/poles";
import { installEnvironment } from "../experimental-setup/SceneController";
import { SceneBoundary } from "../experimental-setup/SceneBoundary";
import { useTheme } from "../../theme/useTheme";
import { useI18n } from "../../i18n/useI18n";
import {
  MAGNET_X,
  MIRROR_X,
  magnetCurrent,
  positionCoordinates,
  type LabSettings,
} from "./model";

export type LabView = "overview" | "top" | "macro";
type Props = {
  settings: LabSettings;
  selected: number;
  onSelect: (index: number) => void;
  view: LabView;
  resetKey: number;
  animate: boolean;
  visible: boolean;
  onFailure: () => void;
};

function Sample({
  resources,
  index,
  settings,
  onSelect,
}: Pick<Props, "settings" | "onSelect"> & {
  resources: SceneResources;
  index: number;
}) {
  const point = positionCoordinates(index, settings.positions[index]!);
  const shift = { x: point.x - MAGNET_X[index]!, y: point.y, z: point.z };
  return (
    <group name={`lab-sample-stage-${index + 1}`}>
      <mesh
        geometry={resources.geometry.box}
        material={resources.materials.stageDark}
        position={[0, -3.04, 1.85]}
        scale={[1.65, 0.24, 1.65]}
      />
      <mesh
        geometry={resources.geometry.box}
        material={resources.materials.stageMetal}
        position={[0, -2.435, 1.85]}
        scale={[1.25, 0.97, 1.25]}
      />
      <group name={`lab-X-stage-${index + 1}`} position={[shift.x, 0, 1.85]}>
        <mesh
          geometry={resources.geometry.box}
          material={resources.materials.stageBody}
          position={[0, -1.78, 0]}
          scale={[1.4, 0.3, 1.35]}
        />
        <mesh
          name="X-left-micrometer"
          geometry={resources.geometry.cylinder}
          material={resources.materials.stageMetal}
          position={[-0.9, -1.78, 0]}
          rotation={[0, 0, Math.PI / 2]}
          scale={[0.1, 0.45, 0.1]}
        />
        <group name={`lab-Y-stage-${index + 1}`} position={[0, 0, shift.z]}>
          <mesh
            geometry={resources.geometry.box}
            material={resources.materials.stageBody}
            position={[0, -1.47, 0]}
            scale={[1.4, 0.28, 1.35]}
          />
          <mesh
            name="Y-front-micrometer"
            geometry={resources.geometry.cylinder}
            material={resources.materials.stageMetal}
            position={[0, -1.47, 0.9]}
            rotation={[Math.PI / 2, 0, 0]}
            scale={[0.105, 0.55, 0.105]}
          />
          <mesh
            geometry={resources.geometry.box}
            material={resources.materials.stageBody}
            position={[0, -0.8, 0]}
            scale={[1.3, 1.04, 1.3]}
          />
          <mesh
            name="Z-upper-right-micrometer"
            geometry={resources.geometry.cylinder}
            material={resources.materials.stageMetal}
            position={[0.88, -0.75, 0]}
            rotation={[0, 0, Math.PI / 2]}
            scale={[0.1, 0.45, 0.1]}
          />
          <mesh
            geometry={resources.geometry.box}
            material={resources.materials.stageMetal}
            position={[0, -0.24, 0]}
            scale={[1.45, 0.1, 1.45]}
          />
          <group name={`lab-Z-stage-${index + 1}`} position={[0, shift.y, 0]}>
            <mesh
              geometry={resources.geometry.box}
              material={resources.materials.stageDark}
              position={[0, -0.16, 0]}
              scale={[1.32, 0.12, 1.32]}
            />
            <mesh
              geometry={resources.geometry.opticalPlate}
              material={resources.materials.stageMetal}
              position={[0, M.deckTop - D.positioning.plateThickness / 2, 0]}
            />
            {[-0.5, 0.5].map((x) => (
              <mesh
                key={x}
                geometry={resources.geometry.cylinder}
                material={resources.materials.stageMetal}
                position={[x, -0.02, 0]}
                scale={[0.045, 0.13, 0.045]}
              />
            ))}
          </group>
        </group>
      </group>
      <group
        name={`lab-yig-mount-${index + 1}`}
        position={[shift.x, shift.y, shift.z]}
      >
        <mesh
          geometry={resources.geometry.sampleArm}
          material={resources.materials.stageBody}
          position={[0, M.armY, 0]}
        />
        <mesh
          geometry={resources.geometry.sampleAdapter}
          material={resources.materials.stageDark}
          position={[0, M.rodY, D.holder.clampZ]}
        />
        <SampleRod resources={resources} onSelect={() => onSelect(index)} />
        <mesh
          name={`lab-YIG-${index + 1}`}
          geometry={resources.geometry.sphere}
          material={resources.materials.yig}
          position={[0, yigCenterY, 0]}
          scale={D.yig.radius}
          onClick={(event) => {
            event.stopPropagation();
            onSelect(index);
          }}
        />
      </group>
    </group>
  );
}

function Magnet({
  resources,
  settings,
  index,
  selected,
  onSelect,
}: Pick<Props, "settings" | "selected" | "onSelect"> & {
  resources: SceneResources;
  index: number;
}) {
  const upperHousing = useRef<Group>(null),
    lowerHousing = useRef<Group>(null);
  const upperPole = useRef<Group>(null),
    lowerPole = useRef<Group>(null);
  const field = (magnetCurrent(settings, index) ?? 0) / 200;
  const top = poles.upper.centerY - poles.upper.length / 2;
  const bottom = poles.lower.centerY + poles.lower.length / 2;
  const color = index === 0 ? "#67d8c3" : "#8fc4ff";
  return (
    <group
      name={`lab-electromagnet-${index + 1}`}
      position={[MAGNET_X[index]!, 0, 0]}
    >
      <SupportFrame resources={resources} onSelect={() => onSelect(index)} />
      <Electromagnet
        resources={resources}
        onSelect={() => onSelect(index)}
        upperRef={upperHousing}
        lowerRef={lowerHousing}
      />
      <PoleTips
        resources={resources}
        onSelect={() => onSelect(index)}
        upperRef={upperPole}
        lowerRef={lowerPole}
      />
      <Sample
        resources={resources}
        settings={settings}
        index={index}
        onSelect={onSelect}
      />
      {Array.from({ length: 7 }, (_, i) => (
        <mesh
          key={i}
          position={[(i - 3) * 0.075, (top + bottom) / 2, -0.16]}
          visible={field > 0}
        >
          <cylinderGeometry args={[0.0035, 0.0035, top - bottom, 6]} />
          <meshBasicMaterial
            color={color}
            transparent
            opacity={0.1 + field * 0.55}
            depthWrite={false}
          />
        </mesh>
      ))}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -3.14, 0]}>
        <ringGeometry args={[2.35, 2.365, 96]} />
        <meshBasicMaterial
          color={color}
          transparent
          opacity={selected === index ? 0.6 : 0.14}
        />
      </mesh>
    </group>
  );
}

function MicrowavePackets({ animate }: { animate: boolean }) {
  const packets = useRef<Group>(null);
  const clock = useRef(0);
  useFrame((_, delta) => {
    if (animate) clock.current += Math.min(delta, 0.05);
    packets.current?.children.forEach((mesh, index) => {
      const reflected = index >= 3;
      const phase =
        (clock.current * 0.16 + (index % 3) / 3 + (reflected ? 0.12 : 0)) % 1;
      mesh.position.x = reflected
        ? MIRROR_X - phase * 12.45
        : -6.9 + phase * 12.45;
    });
  });
  return (
    <group ref={packets}>
      {Array.from({ length: 6 }, (_, index) => (
        <mesh
          key={index}
          position={[-6 + (index % 3) * 4, 0.094, index < 3 ? -0.015 : 0.04]}
          scale={[0.32, 0.015, 0.025]}
        >
          <sphereGeometry args={[1, 16, 8]} />
          <meshBasicMaterial
            color={index < 3 ? "#75d6c2" : "#8fc4ff"}
            transparent
            opacity={0.9}
            toneMapped={false}
          />
        </mesh>
      ))}
    </group>
  );
}

function CameraRig({
  view,
  selected,
  settings,
  onFailure,
  resetKey,
}: Pick<Props, "view" | "selected" | "settings" | "onFailure" | "resetKey">) {
  const { camera, gl, size, invalidate } = useThree();
  const controls = useRef<OrbitControls | null>(null);
  const point = positionCoordinates(selected, settings.positions[selected]!);
  const focusX = view === "macro" ? point.x : -0.6;
  const focusY = view === "macro" ? yigCenterY + point.y : 0.65;
  const focusZ = view === "macro" ? point.z : 0.25;
  useEffect(() => {
    const orbit = new OrbitControls(camera, gl.domElement);
    orbit.enableDamping = false;
    orbit.enablePan = false;
    orbit.minDistance = 0.45;
    orbit.maxDistance = 45;
    orbit.minPolarAngle = 0.08;
    orbit.maxPolarAngle = Math.PI * 0.82;
    const onChange = () => invalidate();
    orbit.addEventListener("change", onChange);
    controls.current = orbit;
    const lost = (event: Event) => {
      event.preventDefault();
      onFailure();
    };
    gl.domElement.addEventListener("webglcontextlost", lost);
    return () => {
      orbit.removeEventListener("change", onChange);
      orbit.dispose();
      controls.current = null;
      gl.domElement.removeEventListener("webglcontextlost", lost);
    };
  }, [camera, gl, invalidate, onFailure]);
  useEffect(() => {
    const target = new Vector3(focusX, focusY, focusZ);
    const aspect = size.width / Math.max(1, size.height);
    if (view === "macro")
      camera.position.set(focusX + 0.42, focusY + 0.34, focusZ + 0.82);
    else if (view === "top")
      camera.position.set(
        focusX,
        focusY +
          Math.max(11.8, 8.4 / (aspect * Math.tan((Math.PI * 21) / 180))),
        focusZ + 0.2,
      );
    else {
      const distance = Math.max(
        14.5,
        8.4 / (aspect * Math.tan((Math.PI * 21) / 180)),
      );
      camera.position.copy(
        new Vector3(0.26, 0.42, 1)
          .normalize()
          .multiplyScalar(distance)
          .add(target),
      );
    }
    camera.lookAt(target);
    (camera as PerspectiveCamera).updateProjectionMatrix();
    if (controls.current) {
      controls.current.target.copy(target);
      controls.current.update();
    }
    invalidate();
  }, [
    view,
    focusX,
    focusY,
    focusZ,
    size.width,
    size.height,
    camera,
    invalidate,
    resetKey,
  ]);
  return null;
}

function markScene(canvas: HTMLCanvasElement) {
  canvas.dataset.labMagnetCount = "2";
  canvas.dataset.labDcCount = "4";
  canvas.dataset.labRightPort = "none";
}

function Scene(props: Props) {
  const { gl, scene, invalidate } = useThree();
  const { resolvedAppearance } = useTheme();
  const resources = useMemo(() => createResources(), []);
  useEffect(() => () => resources.dispose(), [resources]);
  useEffect(() => installEnvironment(scene, gl), [scene, gl]);
  useEffect(() => {
    markScene(gl.domElement);
    invalidate();
  }, [props.settings, gl, invalidate]);
  return (
    <>
      <CameraRig {...props} />
      <ambientLight intensity={resolvedAppearance === "dark" ? 1.3 : 1.8} />
      <directionalLight position={[2, 8, 7]} intensity={2.8} />
      <directionalLight
        position={[-7, 2, -2]}
        intensity={1.6}
        color="#a8c5eb"
      />
      <group dispose={null}>
        {[0, 1].map((index) => (
          <Magnet key={index} index={index} resources={resources} {...props} />
        ))}
        <mesh
          name="lab-long-waveguide"
          geometry={resources.geometry.box}
          material={resources.materials.substrate}
          position={[0, 0, 0]}
          scale={[13.1, 0.09, 1.2]}
        />
        <mesh
          name="lab-center-conductor-open"
          geometry={resources.geometry.cube}
          material={resources.materials.gold}
          position={[-0.5, 0.051, 0]}
          scale={[12.1, 0.012, 0.16]}
        />
        {[-1, 1].map((side) => (
          <mesh
            key={side}
            geometry={resources.geometry.cube}
            material={resources.materials.gold}
            position={[0, 0.051, side * 0.39]}
            scale={[13.1, 0.012, 0.42]}
          />
        ))}
        <mesh
          name="lab-input-connector"
          geometry={resources.geometry.cylinder}
          material={resources.materials.aluminum}
          rotation={[0, 0, Math.PI / 2]}
          position={[-6.7, 0, 0]}
          scale={[0.13, 0.4, 0.13]}
        />
        <mesh
          name="lab-input-blue-cable"
          geometry={resources.geometry.cylinder}
          material={resources.materials.rubber}
          rotation={[0, 0, Math.PI / 2]}
          position={[-7.5, 0, 0]}
          scale={[0.06, 1.3, 0.06]}
        />
      </group>
      <MicrowavePackets animate={props.animate} />
      <mesh
        rotation={[-Math.PI / 2, 0, 0]}
        position={[0, -3.16, 0]}
        receiveShadow
      >
        <planeGeometry args={[22, 10]} />
        <meshStandardMaterial
          color={resolvedAppearance === "dark" ? "#111e29" : "#e8dfd1"}
          metalness={0.5}
          roughness={0.7}
        />
      </mesh>
      <gridHelper
        args={[
          22,
          44,
          resolvedAppearance === "dark" ? "#243c4c" : "#b7a58f",
          resolvedAppearance === "dark" ? "#172b39" : "#d2c5b2",
        ]}
        position={[0, -3.155, 0]}
      />
    </>
  );
}

export function LabDiagram({
  settings,
  selected,
  onSelect,
}: Pick<Props, "settings" | "selected" | "onSelect">) {
  const { t } = useI18n();
  return (
    <svg
      className="il-diagram"
      viewBox="0 0 960 440"
      role="img"
      aria-label={t("lab.stageTitle")}
    >
      <defs>
        <linearGradient id="il-board" x2="0" y2="1">
          <stop stopColor="#e2bb69" />
          <stop offset="1" stopColor="#947032" />
        </linearGradient>
      </defs>
      <path d="M56 234H861" stroke="url(#il-board)" strokeWidth="62" />
      <path d="M56 234H810" stroke="var(--color-accent)" strokeWidth="3" />
      <path
        d="M825 203V265"
        stroke="var(--color-text-secondary)"
        strokeWidth="2"
        strokeDasharray="4 5"
      />
      <text x="64" y="315">
        {t("lab.input")}
      </text>
      <text x="730" y="315">
        {t("lab.mirror")}
      </text>
      {[0, 1].map((index) => {
        const position = settings.positions[index]!;
        const x = 638 - index * 352 + position.x * 0.22;
        const y = 222 - position.z * 0.12;
        const color = index === 0 ? "var(--il-one)" : "var(--il-two)";
        return (
          <g
            key={index}
            data-diagram-yig={index + 1}
            onClick={() => onSelect(index)}
          >
            <rect
              x={600 - index * 352}
              y="72"
              width="82"
              height="84"
              rx="12"
              fill="var(--color-surface-elevated)"
              stroke="var(--color-border-strong)"
            />
            <rect
              x={611 - index * 352}
              y="156"
              width="60"
              height="34"
              rx="8"
              fill="var(--color-text-muted)"
            />
            <rect
              x={611 - index * 352}
              y="266"
              width="60"
              height="34"
              rx="8"
              fill="var(--color-text-muted)"
            />
            <rect
              x={600 - index * 352}
              y="300"
              width="82"
              height="70"
              rx="12"
              fill="var(--color-surface-elevated)"
              stroke="var(--color-border-strong)"
            />
            <path
              d={`M${x} ${y}V${y - 21}H${x + 50}`}
              stroke="var(--color-text-secondary)"
              fill="none"
            />
            <circle cx={x} cy={y} r="10" fill={color} />
            <circle
              cx={x}
              cy={y}
              r="20"
              fill="none"
              stroke={color}
              opacity={selected === index ? 0.6 : 0.2}
            />
            <text x={596 - index * 352} y="47">
              YIG {index + 1}
            </text>
            <text x={602 - index * 352} y="122">
              DC {index * 2 + 1}
            </text>
            <text x={602 - index * 352} y="345">
              DC {index * 2 + 2}
            </text>
          </g>
        );
      })}
      <path
        d="m112 229 20 5-20 5m40-5h62m560-5-20 5 20 5m-40-5h-62"
        stroke="var(--color-accent)"
        fill="none"
      />
    </svg>
  );
}

export function LabScene(props: Props & { fallback: boolean }) {
  return props.fallback ? (
    <LabDiagram {...props} />
  ) : (
    <SceneBoundary
      fallback={<LabDiagram {...props} />}
      onFailure={props.onFailure}
    >
      <Canvas
        style={{ position: "absolute", inset: 0 }}
        frameloop={
          props.visible ? (props.animate ? "always" : "demand") : "never"
        }
        dpr={[1, 1.5]}
        camera={{ position: [7, 8.5, 17], fov: 42, near: 0.05, far: 100 }}
        gl={{ antialias: true, alpha: true, powerPreference: "low-power" }}
      >
        <Scene {...props} />
      </Canvas>
    </SceneBoundary>
  );
}
