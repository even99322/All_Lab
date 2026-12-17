import { useEffect, useMemo, useRef } from "react";
import type { RefObject } from "react";
import { Canvas, useThree, useFrame } from "@react-three/fiber";
import { CanvasTexture, SRGBColorSpace, Vector3 } from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { BenchInstrument } from "../experimental-setup/geometry/BenchInstrument";
import { createResources } from "../experimental-setup/resources";
import { equipmentSizes } from "../experimental-setup/config/equipment";
import type { Instrument } from "./state";
type Props = {
  instrument: Instrument;
  readout: string;
  active: boolean;
  front: boolean;
  onHotspot: (index: number) => void;
  light: boolean;
};
function Model({
  instrument,
  readout,
  active,
  front,
  onHotspot,
  light,
  cueRoot,
}: Props & { cueRoot: RefObject<HTMLDivElement | null> }) {
  const kind = instrument === "quantum" ? "quantum-controller" : instrument;
  const id =
    instrument === "dc"
      ? "dc-source"
      : instrument === "quantum"
        ? "quantum-controller"
        : "vna";
  const [w, h, d] = equipmentSizes[kind];
  const resources = useMemo(() => createResources(), []);
  const { camera, gl, invalidate, size } = useThree();
  const disposal = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (disposal.current) clearTimeout(disposal.current);
    return () => {
      disposal.current = setTimeout(() => resources.dispose(), 0);
    };
  }, [resources]);
  useEffect(() => {
    const fit =
      Math.max(w / Math.max(size.width / size.height, 0.5), h * 1.4) * 1.6 +
      d / 2;
    camera.position.set(
      front ? 0 : w * 0.25,
      front ? 0.05 : h * 0.9,
      fit * 1.12,
    );
    camera.lookAt(0, 0, d * 0.2);
    const orbit = new OrbitControls(camera, gl.domElement);
    orbit.target.set(0, 0, d * 0.2);
    orbit.update();
    orbit.enablePan = false;
    orbit.enableZoom = false;
    orbit.minPolarAngle = Math.PI * 0.2;
    orbit.maxPolarAngle = Math.PI * 0.78;
    const change = () => invalidate();
    orbit.addEventListener("change", change);
    invalidate();
    return () => {
      orbit.removeEventListener("change", change);
      orbit.dispose();
    };
  }, [camera, gl, invalidate, size.width, size.height, front, w, h, d]);
  useEffect(() => {
    invalidate();
  }, [readout, active, light, invalidate]);
  const display = useMemo(() => {
    const c = document.createElement("canvas");
    c.width = 640;
    c.height = 180;
    const ctx = c.getContext("2d")!;
    ctx.fillStyle = "#081922";
    ctx.fillRect(0, 0, 640, 180);
    ctx.fillStyle = active ? "#7ff2cc" : "#9aadb7";
    ctx.font = "bold 54px monospace";
    ctx.fillText(readout, 24, 100);
    ctx.font = "22px monospace";
    ctx.fillStyle = "#708a97";
    ctx.fillText("TRAINING / SETPOINT", 24, 145);
    const texture = new CanvasTexture(c);
    texture.colorSpace = SRGBColorSpace;
    return texture;
  }, [readout, active]);
  useEffect(() => () => display.dispose(), [display]);
  const dots: [number, number][] =
    instrument === "dc"
      ? [
          [0.598, 0.31],
          [-0.39, -0.26],
          [-0.22, -0.09],
        ]
      : instrument === "vna"
        ? [
            [-1.1, 0.3],
            [1.6, 0.45],
            [0.45, -1.08],
          ]
        : [
            [-1.35, -0.22],
            [0.3, -0.22],
            [1.6, 0.62],
          ];
  const hotspotVector = useMemo(() => new Vector3(), []);
  useFrame(({ gl: renderer, camera: frameCamera, size: frameSize }) => {
    renderer.domElement.dataset.studioHotspots = JSON.stringify(
      dots.map(([x, y], index) => {
        hotspotVector.set(x, y, d / 2 + 0.24).project(frameCamera);
        const point = [
          (hotspotVector.x * 0.5 + 0.5) * frameSize.width,
          (-hotspotVector.y * 0.5 + 0.5) * frameSize.height,
        ];
        const cue = cueRoot.current?.querySelector<HTMLElement>(
          `[data-model-cue="${index}"]`,
        );
        if (cue) {
          cue.style.left = point[0] + "px";
          cue.style.top = point[1] + "px";
          cue.style.visibility =
            frameCamera.position.z > d / 2 + 0.24 &&
            hotspotVector.z >= -1 &&
            hotspotVector.z <= 1
              ? "visible"
              : "hidden";
        }
        return point;
      }),
    );
  });
  const labels = useMemo(
    () =>
      [1, 2, 3].map((number) => {
        const c = document.createElement("canvas");
        c.width = c.height = 96;
        const ctx = c.getContext("2d")!;
        ctx.fillStyle = "#0b2733";
        ctx.font = "bold 58px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(String(number), 48, 48);
        const texture = new CanvasTexture(c);
        texture.colorSpace = SRGBColorSpace;
        return texture;
      }),
    [],
  );
  useEffect(
    () => () => labels.forEach((texture) => texture.dispose()),
    [labels],
  );
  return (
    <>
      <ambientLight intensity={light ? 1.7 : 1.05} />
      <directionalLight position={[2, 5, 7]} intensity={2.2} />
      <directionalLight
        position={[-4, 2, -3]}
        intensity={1.1}
        color="#86bbd7"
      />
      <BenchInstrument kind={kind} id={id} resources={resources} />
      {instrument === "dc" && (
        <mesh position={[-w * 0.16, h * 0.12, d / 2 + 0.035]}>
          <planeGeometry args={[w * 0.55, h * 0.4]} />
          <meshBasicMaterial map={display} toneMapped={false} />
        </mesh>
      )}
      {instrument !== "quantum" &&
        dots.map(([x, y], index) => (
          <group key={index} position={[x, y, d / 2 + 0.24]}>
            <mesh
              onClick={(event) => {
                event.stopPropagation();
                onHotspot(index);
              }}
              onPointerOver={() => {
                gl.domElement.style.cursor = "pointer";
              }}
              onPointerOut={() => {
                gl.domElement.style.cursor = "grab";
              }}
            >
              <sphereGeometry
                args={[instrument === "dc" ? 0.083 : 0.11, 18, 12]}
              />
              <meshStandardMaterial
                color={active ? "#83e4c5" : "#61b6cd"}
                emissive="#256677"
                emissiveIntensity={0.4}
                metalness={0.35}
                roughness={0.25}
              />
            </mesh>
            <mesh
              position={[0, 0, instrument === "dc" ? 0.09 : 0.12]}
              onClick={(event) => {
                event.stopPropagation();
                onHotspot(index);
              }}
            >
              <planeGeometry
                args={[
                  instrument === "dc" ? 0.11 : 0.15,
                  instrument === "dc" ? 0.11 : 0.15,
                ]}
              />
              <meshBasicMaterial
                map={labels[index]}
                transparent
                toneMapped={false}
              />
            </mesh>
            <mesh rotation={[0, 0, 0]}>
              <ringGeometry
                args={[
                  instrument === "dc" ? 0.105 : 0.14,
                  instrument === "dc" ? 0.12 : 0.16,
                  32,
                ]}
              />
              <meshBasicMaterial
                color="#8edbc8"
                transparent
                opacity={0.8}
                depthWrite={false}
              />
            </mesh>
          </group>
        ))}
    </>
  );
}
export function InstrumentModel(props: Props) {
  const cueRoot = useRef<HTMLDivElement>(null);
  return (
    <div className="instrument-training-model">
      <Canvas
        frameloop="demand"
        dpr={[1, 1.5]}
        camera={{ fov: 38, near: 0.1, far: 100 }}
        gl={{ antialias: true, alpha: true }}
        aria-label="Interactive training model"
        onCreated={({ gl }) => {
          gl.domElement.dataset.modelReuse = "BenchInstrument";
          gl.domElement.style.cursor = "grab";
        }}
      >
        <Model {...props} cueRoot={cueRoot} />
      </Canvas>
      {props.instrument === "quantum" && (
        <div ref={cueRoot} className="quantum-model-cues">
          {["QA In / Out", "SG Output", "Status / LabOne"].map(
            (label, index) => (
              <button
                key={label}
                type="button"
                className="quantum-model-cue"
                data-model-cue={index}
                aria-label={label}
                title={label}
                style={{ visibility: "hidden" }}
                onClick={() => props.onHotspot(index)}
              >
                <span aria-hidden="true">{index + 1}</span>
              </button>
            ),
          )}
        </div>
      )}
    </div>
  );
}
