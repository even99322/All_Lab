import {
  AdditionalInstruments,
  FocusedInstrument,
} from "./geometry/EquipmentShowcase";
import { poles } from "./config/poles";
import { cradle } from "./config/cradle";
import { pullStages, type EquipmentId } from "./config/equipment";
import { MicrowaveSupports } from "./geometry/MicrowaveSupports";
import { useEffect, useMemo, useRef, useState } from "react";
import type { RefObject } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import {
  Group,
  Object3D,
  PerspectiveCamera,
  PCFShadowMap,
  Vector3,
} from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { useTheme } from "../../theme/useTheme";
import { dimensions as D } from "./config/dimensions";
import type { PartId } from "./config/dimensions";
import { samplePose, type SceneRuntime } from "./config/stages";
import { createResources } from "./resources";
import { OpticalTable, SupportFrame } from "./geometry/SupportFrame";
import { Electromagnet, PoleTips } from "./geometry/Electromagnet";
import { Waveguide, YIGSphere, Cables } from "./geometry/Waveguide";
import { SampleRod, SamplePositioner } from "./geometry/SampleHolder";
import { InstrumentRack } from "./geometry/InstrumentRack";
import { ScientificEffects } from "./effects/ScientificEffects";
import {
  SceneController,
  installEnvironment,
  bindScene,
  setStudioAppearance,
} from "./SceneController";

type SceneProps = {
  runtime: RefObject<SceneRuntime>;
  focusedEquipment: EquipmentId | null;
  exploring: boolean;
  onSelect: (part: PartId) => void;
  mobile: boolean;
  onFailure: () => void;
};
function EquipmentScene({
  runtime,
  exploring,
  onSelect,
  mobile,
  onFailure,
}: SceneProps) {
  const { camera, gl, scene, size, invalidate } = useThree();
  const { resolvedAppearance } = useTheme();
  const resources = useMemo(() => createResources(), []);
  const external = useRef<Group>(null);
  const theoryContext = useRef<Group>(null);
  const depthCenters = useMemo(
    () => ({ board: new Vector3(), yig: new Vector3() }),
    [],
  );
  const positioner = useRef<Group>(null);
  const upperHousing = useRef<Group>(null),
    lowerHousing = useRef<Group>(null);
  const upperPole = useRef<Group>(null),
    lowerPole = useRef<Group>(null);
  const controls = useRef<OrbitControls | null>(null);
  const context = useRef<Group>(null);
  // the pulled-out model stays mounted while it slides back into the rack
  const [shown, setShown] = useState<EquipmentId | null>(null);
  const originals = useRef(new Map<string, Object3D[]>());
  const originalsOf = (id: EquipmentId): Object3D[] => {
    const cached = originals.current.get(id);
    if (cached) return cached;
    const names =
      id === "vna"
        ? ["ZNA-four-port"]
        : id === "dc-source"
          ? ["DC-supply-1", "DC-supply-2"]
          : id === "electromagnet"
            ? ["support-frame"]
            : ["additional-unit-" + id];
    const found = names
      .map((name) => context.current?.getObjectByName(name))
      .filter((o): o is Object3D => !!o);
    if (found.length) originals.current.set(id, found);
    return found;
  };
  const controller = useMemo(
    () =>
      new SceneController(camera as PerspectiveCamera, gl, resources, {
        external,
        positioner,
        upperHousing,
        lowerHousing,
        upperPole,
        lowerPole,
      }),
    [camera, gl, resources],
  );
  useEffect(() => () => resources.dispose(), [resources]);
  useEffect(() => {
    setStudioAppearance(resources, resolvedAppearance);
    invalidate();
  }, [resources, resolvedAppearance, invalidate]);
  useEffect(() => installEnvironment(scene, gl), [gl, scene]);
  useEffect(
    () => bindScene(runtime, gl, invalidate, onFailure, scene, camera),
    [runtime, invalidate, gl, onFailure, scene, camera],
  );
  useEffect(() => {
    if (!exploring) return;
    const orbit = new OrbitControls(camera, gl.domElement);
    orbit.target.copy(controller.target);
    orbit.enableDamping = true;
    orbit.dampingFactor = 0.075;
    orbit.enablePan = false;
    orbit.minDistance = 0.12;
    orbit.maxDistance = 48;
    orbit.maxPolarAngle = Math.PI * 0.94;
    const onChange = () => invalidate();
    orbit.addEventListener("change", onChange);
    controls.current = orbit;
    return () => {
      orbit.removeEventListener("change", onChange);
      orbit.dispose();
      controls.current = null;
    };
  }, [exploring, camera, gl, invalidate, controller]);
  useFrame(({ gl: frameGL }, delta) => {
    const r = runtime.current;
    if (controller.advancePull(r, delta)) invalidate();
    const model = r.pullId && r.pullId !== "code-generator" ? r.pullId : null;
    if (model !== shown) setShown(model);
    if (context.current)
      context.current.visible =
        r.pullId === "code-generator"
          ? !r.focusedEquipment
          : pullStages(r.focusPull).fade < 0.999;
    frameGL.domElement.dataset.focusPull = r.focusPull.toFixed(3);
    frameGL.domElement.dataset.apparatusContextVisible = String(
      scene.getObjectByName("apparatus-context")?.visible ?? false,
    );
    frameGL.domElement.dataset.microwaveSupportCount = String(
      scene.getObjectByName("microwave-cable-supports")?.children.length ?? 0,
    );
    if (upperPole.current && lowerPole.current) {
      frameGL.domElement.dataset.poleFaceGap = String(
        upperPole.current.position.y -
          poles.upper.length / 2 -
          (lowerPole.current.position.y + poles.lower.length / 2),
      );
      frameGL.domElement.dataset.lowerCradleRoofY = String(
        cradle.topY + lowerPole.current.position.y - poles.lower.centerY,
      );
      frameGL.domElement.dataset.upperPoleY = String(
        upperPole.current.position.y,
      );
      frameGL.domElement.dataset.lowerPoleY = String(
        lowerPole.current.position.y,
      );
    }
    const board = scene.getObjectByName("waveguide-board");
    const yig = scene.getObjectByName("YIG-1");
    if (board && yig) {
      board.getWorldPosition(depthCenters.board);
      yig.getWorldPosition(depthCenters.yig);
      frameGL.domElement.dataset.yigDepthOffset = (
        depthCenters.yig.z - depthCenters.board.z
      ).toFixed(6);
    }
    // At the abstract two-mode conclusion, hardware must not occlude the shared bath.
    if (theoryContext.current)
      theoryContext.current.visible =
        samplePose(runtime.current.progress).effects < 0.99;
    frameGL.domElement.dataset.physicalWaveguideVisible = String(
      theoryContext.current?.visible ?? true,
    );
    controls.current?.update();
    controller.step(
      runtime.current,
      delta,
      size.width,
      size.height,
      !!controls.current,
    );
    // the rack copy of the pulled unit is hidden so it is not drawn twice
    for (const id of [
      "vna",
      "dc-source",
      "quantum-controller",
      "spectrum-analyzer",
      "rf-signal-generator-1",
      "rf-signal-generator-2",
      "electromagnet",
    ] as const) {
      const hide = shown === id;
      for (const o of originalsOf(id)) o.visible = !hide;
      if (id === "electromagnet" && hide)
        for (const g of [upperHousing, lowerHousing, upperPole, lowerPole])
          if (g.current) g.current.visible = false;
    }
  });
  const props = { resources, onSelect };
  return (
    <group dispose={null}>
      <ambientLight intensity={0.18} />
      <hemisphereLight args={["#e5f1ff", "#48515a", 0.45]} />
      <directionalLight
        position={[-3.5, 8.5, 5]}
        intensity={2.2}
        color="#fff4dd"
        castShadow
        shadow-mapSize-width={mobile ? 1024 : 2048}
        shadow-mapSize-height={mobile ? 1024 : 2048}
        shadow-camera-left={-6}
        shadow-camera-right={6}
        shadow-camera-top={6}
        shadow-camera-bottom={-6}
        shadow-bias={-0.0002}
      />
      <directionalLight position={[5, 3, -6]} intensity={1.0} color="#d8eafd" />
      <pointLight
        position={[-5, 1, 4]}
        intensity={16}
        distance={18}
        decay={2}
      />
      <group name="apparatus-context" ref={context}>
        <group ref={external}>
          <mesh
            geometry={resources.geometry.floorPlane}
            material={resources.materials.floor}
            position={[0, D.table.y - D.table.height / 2 - 0.045, 0]}
            rotation={[-Math.PI / 2, 0, 0]}
            scale={[200, 200, 1]}
            receiveShadow
          />
          <OpticalTable {...props} />
          <SupportFrame {...props} />
          <Cables resources={resources} />
          <MicrowaveSupports resources={resources} />
        </group>
        <Electromagnet
          {...props}
          upperRef={upperHousing}
          lowerRef={lowerHousing}
        />
        <PoleTips {...props} upperRef={upperPole} lowerRef={lowerPole} />
        <group ref={theoryContext} name="physical-waveguide-and-rod">
          <Waveguide {...props} />
          <SampleRod {...props} />
          <YIGSphere {...props} />
        </group>
        <SamplePositioner {...props} groupRef={positioner} />
        <InstrumentRack resources={resources} runtime={runtime} />
        <AdditionalInstruments resources={resources} runtime={runtime} />
        <ScientificEffects resources={resources} runtime={runtime} />
      </group>
      {shown && (
        <FocusedInstrument
          key={shown}
          id={shown}
          resources={resources}
          runtime={runtime}
        />
      )}
    </group>
  );
}
export function ExperimentalScene({
  active,
  reducedMotion,
  playing,
  onReady,
  ...props
}: SceneProps & {
  active: boolean;
  reducedMotion: boolean;
  playing: boolean;
  onReady: () => void;
}) {
  return (
    <Canvas
      camera={{ position: [8.2, 5.7, 13.6], fov: 41, near: 0.025, far: 150 }}
      dpr={props.mobile ? [1, 1.35] : [1, 1.75]}
      shadows={{ type: PCFShadowMap }}
      frameloop={
        active && !reducedMotion && (playing || props.exploring)
          ? "always"
          : "demand"
      }
      gl={{
        antialias: true,
        alpha: true,
        powerPreference: "high-performance",
      }}
      onCreated={({ gl }) => {
        gl.domElement.dataset.webglStatus = "ready";
        onReady();
      }}
    >
      <EquipmentScene {...props} />
    </Canvas>
  );
}
