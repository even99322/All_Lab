import { useEffect, useRef, type ReactNode } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { BufferGeometry, Material, Texture, Vector3, Spherical } from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { SceneBoundary } from "../experimental-setup/SceneBoundary";
export type CameraControllerProps = {
  revision: number;
  section?: boolean;
  active: boolean;
  /** camera distance factor: < 1 brings the camera closer */
  zoom?: number;
};
/** Shared camera: camera interactions never alter model parameters or invoke a solver. */
export function CameraController({
  revision,
  section = false,
  active,
  zoom = 1,
}: CameraControllerProps) {
  const { camera, gl, invalidate, size } = useThree(),
    controls = useRef<OrbitControls | null>(null);
  useEffect(() => {
    const c = new OrbitControls(camera, gl.domElement);
    controls.current = c;
    c.enablePan = false;
    c.enableDamping = true;
    c.dampingFactor = 0.1;
    c.minDistance = 5;
    c.maxDistance = 30;
    c.minPolarAngle = 0.12;
    c.maxPolarAngle = Math.PI * 0.48;
    c.target.set(0, 0.6, 0);
    const change = () => {
      gl.domElement.dataset.cameraPosition = camera.position
        .toArray()
        .map((x) => x.toFixed(3))
        .join(",");
      invalidate();
    };
    c.addEventListener("change", change);
    const keyboard = (event: KeyboardEvent) => {
      const keys = [
        "ArrowLeft",
        "ArrowRight",
        "ArrowUp",
        "ArrowDown",
        "+",
        "=",
        "-",
      ];
      if (!keys.includes(event.key)) return;
      event.preventDefault();
      const offset = new Vector3().subVectors(camera.position, c.target),
        sp = new Spherical().setFromVector3(offset);
      if (event.key === "ArrowLeft") sp.theta -= 0.12;
      if (event.key === "ArrowRight") sp.theta += 0.12;
      if (event.key === "ArrowUp") sp.phi = Math.max(0.12, sp.phi - 0.12);
      if (event.key === "ArrowDown")
        sp.phi = Math.min(Math.PI * 0.48, sp.phi + 0.12);
      if (event.key === "+" || event.key === "=")
        sp.radius = Math.max(5, sp.radius * 0.9);
      if (event.key === "-") sp.radius = Math.min(30, sp.radius / 0.9);
      camera.position.copy(c.target).add(offset.setFromSpherical(sp));
      c.update();
      change();
    };
    gl.domElement.addEventListener("keydown", keyboard);
    c.update();
    return () => {
      c.removeEventListener("change", change);
      gl.domElement.removeEventListener("keydown", keyboard);
      c.dispose();
      controls.current = null;
    };
  }, [camera, gl, invalidate]);
  useEffect(() => {
    const fit = Math.max(1, 1.7 / (size.width / size.height)) * zoom;
    camera.position.set(
      section ? 0 : 4.8 * fit,
      section ? 14 * fit : 7 * fit,
      section ? 0.02 : 12 * fit,
    );
    controls.current?.target.set(0, 0.6, 0);
    controls.current?.update();
    camera.lookAt(0, 0.6, 0);
    invalidate();
  }, [camera, invalidate, revision, section, size.width, size.height, zoom]);
  useFrame(() => {
    if (active) controls.current?.update();
  });
  return null;
}
/** Observe actual dispose events for scene-owned resources; renderer internal caches are separate. */
function ResourceLedger() {
  const { scene, gl } = useThree();
  const ledger = useRef({
    live: new Map<
      BufferGeometry | Material | Texture,
      { kind: number; release: () => void }
    >(),
    allocated: [0, 0, 0],
    disposed: [0, 0, 0],
  });
  useFrame(() => {
    const state = ledger.current;
    const watch = (
      resource: BufferGeometry | Material | Texture,
      kind: number,
    ) => {
      if (state.live.has(resource)) return;
      state.allocated[kind]!++;
      const release = () => {
        state.disposed[kind]!++;
        state.live.delete(resource);
        resource.removeEventListener("dispose", release);
      };
      state.live.set(resource, { kind, release });
      resource.addEventListener("dispose", release);
    };
    scene.traverse((object) => {
      const x = object as typeof object & {
        geometry?: BufferGeometry;
        material?: Material | Material[];
      };
      if (x.geometry) watch(x.geometry, 0);
      const materials = x.material
        ? Array.isArray(x.material)
          ? x.material
          : [x.material]
        : [];
      for (const material of materials) {
        watch(material, 1);
        for (const value of Object.values(material))
          if (value instanceof Texture) watch(value, 2);
      }
    });
  });
  useEffect(() => {
    const state = ledger.current,
      element = gl.domElement;
    return () => {
      setTimeout(() => {
        for (let i = 0; i < 3; i++) {
          const key = ["geometries", "materials", "textures"][i]!;
          element.setAttribute(`data-owned-${key}`, String(state.allocated[i]));
          element.setAttribute(
            `data-disposed-${key}`,
            String(state.disposed[i]),
          );
        }
        for (const [resource, info] of state.live)
          resource.removeEventListener("dispose", info.release);
        state.live.clear();
      }, 950);
    };
  }, [gl]);
  return null;
}
function PerformanceController({
  revision,
  active,
  onFailure,
  playing,
  model,
}: {
  revision: number;
  active: boolean;
  playing: boolean;
  model: string;
  onFailure: () => void;
}) {
  const { gl } = useThree();
  const samples = useRef<number[]>([]),
    last = useRef(0);
  useEffect(() => {
    const el = gl.domElement;
    el.setAttribute("data-revision", String(revision));
    el.setAttribute("data-model", model);
  }, [gl, revision, model]);
  useEffect(() => {
    const el = gl.domElement;
    const lost = (e: Event) => {
      e.preventDefault();
      el.setAttribute("data-context-state", "lost");
      onFailure();
    };
    el.addEventListener("webglcontextlost", lost);
    el.setAttribute("data-context-state", "ready");
    el.removeAttribute("data-resources-disposed");
    return () => {
      el.removeEventListener("webglcontextlost", lost);
      el.setAttribute("data-resources-disposed", "true");
      setTimeout(() => {
        el.setAttribute(
          "data-geometries-after-unmount",
          String(gl.info.memory.geometries),
        );
        el.setAttribute(
          "data-textures-after-unmount",
          String(gl.info.memory.textures),
        );
      }, 900);
    };
  }, [gl, onFailure]);
  useEffect(() => {
    last.current = 0;
    samples.current = [];
  }, [active, playing, model]);
  useFrame(() => {
    const now = performance.now();
    if (active && playing && last.current) {
      const dt = now - last.current;
      if (dt > 0) {
        samples.current.push(dt);
        if (samples.current.length > 240) samples.current.shift();
      }
    }
    last.current = active && playing ? now : 0;
    const a = samples.current;
    if (a.length >= 20) {
      const mean = a.reduce((x, y) => x + y, 0) / a.length;
      if (a.length >= 60 && mean > 34 && gl.getPixelRatio() > 1) {
        gl.setPixelRatio(1);
        gl.domElement.setAttribute("data-quality", "reduced-dpr");
      }
      Object.assign(gl.domElement.dataset, {
        fps: (1000 / mean).toFixed(1),
        frameTimeMs: mean.toFixed(2),
        drawCalls: String(gl.info.render.calls),
        geometries: String(gl.info.memory.geometries),
        textures: String(gl.info.memory.textures),
        triangles: String(gl.info.render.triangles),
        samples: String(a.length),
      });
    }
  });
  return null;
}
export function ScientificSceneCanvas({
  children,
  light,
  playing,
  active,
  revision,
  cameraRevision,
  section = false,
  onFailure,
  fallback,
  model,
  label,
}: {
  children: ReactNode;
  light: boolean;
  playing: boolean;
  active: boolean;
  revision: number;
  cameraRevision: number;
  section?: boolean;
  onFailure: () => void;
  fallback: ReactNode;
  model: string;
  label: string;
}) {
  return (
    <SceneBoundary fallback={fallback} onFailure={onFailure}>
      <Canvas
        frameloop={active ? (playing ? "always" : "demand") : "never"}
        dpr={[
          1,
          typeof window !== "undefined" && window.innerWidth < 768 ? 1.25 : 1.5,
        ]}
        camera={{ position: [5, 7, 12], fov: 38, near: 0.1, far: 100 }}
        gl={{ antialias: true, alpha: false, powerPreference: "low-power" }}
        onCreated={({ gl }) => {
          gl.domElement.dataset.scientificCanvas = model;
          if (model.includes("cpa")) gl.domElement.dataset.cpaCanvas = "true";
          gl.domElement.setAttribute("aria-label", label);
          gl.domElement.setAttribute("tabindex", "0");
        }}
      >
        <color attach="background" args={[light ? "#f0eade" : "#091923"]} />
        <ambientLight intensity={light ? 1.8 : 1.2} />
        <directionalLight position={[2, 8, 5]} intensity={3} />
        <pointLight
          position={[-5, 4, -3]}
          intensity={9}
          color={light ? "#ffdca8" : "#76d9d0"}
        />
        <CameraController
          revision={cameraRevision}
          zoom={
            model.startsWith("qel.yig")
              ? 0.58
              : model.startsWith("qel.gse")
                ? 0.8
                : 1
          }
          section={section}
          active={active}
        />
        <PerformanceController
          revision={revision}
          model={model}
          active={active}
          playing={playing}
          onFailure={onFailure}
        />
        <ResourceLedger />
        {children}
      </Canvas>
    </SceneBoundary>
  );
}
