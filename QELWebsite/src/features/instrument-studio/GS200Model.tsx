import { useEffect, useMemo, useRef, useState, useCallback } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import {
  CanvasTexture,
  SRGBColorSpace,
  Vector3,
  PlaneGeometry,
  type Camera,
  OrthographicCamera,
} from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import gsap from "gsap";
import { useGSAP } from "@gsap/react";
import { panelKeys, panelPoint, panelTerminals, drawGs200 } from "./gs200Panel";
import {
  dcReadout,
  dcDigits,
  dcReducer,
  initialDc,
  dcMaxCurrentStep,
} from "./state";
import type { DcState, DcAction } from "./state";
gsap.registerPlugin(useGSAP);
type Props = {
  state: DcState;
  dispatch: (a: DcAction) => void;
  lesson: number;
  front: boolean;
  zh: boolean;
  light: boolean;
  fallback?: boolean;
  onFailure?: () => void;
  onAdvance?: () => void;
};
const cues = [
  ["power"],
  ["limit", "numlock", "up-2", "down-4", "enter"],
  ["range-up", "range-up", "range-up"],
  ["numlock", "output"],
  ["up-2"],
  ["up-3", "up-3", "up-3", "up-4", "up-4", "up-4"],
  ["range-down"],
];
function stepDone(lesson: number, s: DcState, id: string) {
  if (lesson === 0) return id === "power" && s.power;
  if (lesson === 1)
    return id === "enter" && s.limit === 30 && s.screen === "source";
  if (lesson === 2) return s.mode === "current" && s.range === 200;
  if (lesson === 3) return s.output && s.level === 0 && !s.numLock;
  if (lesson === 4) return Math.abs(s.level - 140) < 0.000001;
  if (lesson === 5) return Math.abs(s.level - 140.33) < 0.000001;
  return s.rangeAccident;
}
function fitCamera(camera: Camera, zoom: number) {
  if (camera instanceof OrthographicCamera) {
    camera.zoom = zoom;
    camera.updateProjectionMatrix();
  }
}
function updateTexture(texture: CanvasTexture, state: DcState, zh: boolean) {
  texture.image = drawGs200(state, zh);
  texture.needsUpdate = true;
}
function FrontScene({ state, front, zh, light, lesson, onFailure }: Props) {
  const { camera, gl, size, invalidate } = useThree();
  const texture = useMemo(() => {
    const t = new CanvasTexture(drawGs200(initialDc, true));
    t.colorSpace = SRGBColorSpace;
    t.anisotropy = 8;
    return t;
  }, []);
  const buttonFaces = useMemo(
    () =>
      panelKeys.map((k) => {
        const g = new PlaneGeometry(k.w / 50, k.h / 50);
        const uv = g.attributes.uv!;
        for (let i = 0; i < uv.count; i++) {
          uv.setXY(
            i,
            (k.x - k.w / 2 + uv.getX(i) * k.w) / 600,
            1 - (k.y + k.h / 2 - uv.getY(i) * k.h) / 244,
          );
        }
        return g;
      }),
    [],
  );
  const disposal = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (disposal.current) clearTimeout(disposal.current);
    return () => {
      disposal.current = setTimeout(() => {
        texture.dispose();
        buttonFaces.forEach((g) => g.dispose());
      }, 0);
    };
  }, [texture, buttonFaces]);
  useEffect(() => {
    updateTexture(texture, state, zh);
    invalidate();
  }, [texture, state, zh, lesson, invalidate]);
  useEffect(() => {
    camera.position.set(front ? 0 : 4, front ? 0 : 3.2, 16);
    camera.lookAt(0, -0.12, -0.35);
    fitCamera(camera, Math.min(size.width / 13.4, size.height / 6.65));
    const orbit = new OrbitControls(camera, gl.domElement);
    orbit.target.set(0, -0.12, -0.35);
    orbit.enablePan = false;
    orbit.enableZoom = false;
    orbit.enableRotate = !front;
    orbit.minAzimuthAngle = -0.55;
    orbit.maxAzimuthAngle = 0.55;
    orbit.minPolarAngle = Math.PI * 0.32;
    orbit.maxPolarAngle = Math.PI * 0.6;
    orbit.update();
    const change = () => invalidate();
    orbit.addEventListener("change", change);
    invalidate();
    return () => {
      orbit.removeEventListener("change", change);
      orbit.dispose();
    };
  }, [camera, gl, size.width, size.height, front, invalidate]);
  useEffect(() => {
    const lost = (event: Event) => {
      event.preventDefault();
      onFailure?.();
    };
    gl.domElement.addEventListener("webglcontextlost", lost);
    return () => gl.domElement.removeEventListener("webglcontextlost", lost);
  }, [gl, onFailure]);
  const v = useMemo(() => new Vector3(), []);
  useFrame(({ gl: renderer, camera: cam, size: frame }) => {
    const root = renderer.domElement.closest(".gs200-viewer");
    if (!root) return;
    const point = (x: number, y: number) => {
      v.set(...panelPoint(x, y, 0.14)).project(cam);
      return [
        (v.x * 0.5 + 0.5) * frame.width,
        (-v.y * 0.5 + 0.5) * frame.height,
      ];
    };
    panelKeys.forEach((k) => {
      const el = root.querySelector<HTMLElement>(`[data-panel-key="${k.id}"]`);
      if (!el) return;
      const p = point(k.x, k.y),
        a = point(k.x - k.w / 2, k.y - k.h / 2),
        b = point(k.x + k.w / 2, k.y + k.h / 2);
      el.style.left = p[0] + "px";
      el.style.top = p[1] + "px";
      el.style.width = Math.max(12, Math.abs(b[0]! - a[0]!)) + "px";
      el.style.height = Math.max(12, Math.abs(b[1]! - a[1]!)) + "px";
    });
    const pulse = root.querySelector<HTMLElement>(".gs200-cue");
    if (pulse) {
      const k = panelKeys.find((k) => k.id === pulse.dataset.cueKey);
      if (k) {
        const p = point(k.x, k.y);
        pulse.style.left = p[0] + "px";
        pulse.style.top = p[1] + "px";
        const viewport = root.parentElement;
        if (
          viewport &&
          root instanceof HTMLElement &&
          root.dataset.lastCue !== k.id
        ) {
          if (viewport.scrollWidth > viewport.clientWidth)
            viewport.scrollLeft = Math.max(
              0,
              Math.min(
                viewport.scrollWidth - viewport.clientWidth,
                p[0]! - viewport.clientWidth / 2,
              ),
            );
          root.dataset.lastCue = k.id;
        }
      }
    }
  });
  return (
    <>
      <ambientLight intensity={light ? 1.7 : 1.4} />
      <directionalLight position={[-3, 6, 8]} intensity={2.6} />
      <directionalLight position={[8, 1, 5]} intensity={1} />
      <group name="GS200-photo-front">
        <mesh position={[0, 0, -2.7]}>
          <boxGeometry args={[12.18, 5.03, 5.35]} />
          <meshStandardMaterial
            color="#4b687c"
            metalness={0.5}
            roughness={0.6}
          />
        </mesh>
        <mesh position={[0, 0, -0.035]}>
          <boxGeometry args={[12.1, 4.97, 0.17]} />
          <meshStandardMaterial
            color="#c2c6c0"
            metalness={0.5}
            roughness={0.4}
          />
        </mesh>
        <mesh position={[0, 0, 0.06]}>
          <planeGeometry args={[12, 4.88]} />
          <meshBasicMaterial map={texture} toneMapped={false} />
        </mesh>
        {panelKeys.map((k, i) => (
          <group key={k.id} position={panelPoint(k.x, k.y, 0.08)}>
            <mesh>
              <boxGeometry args={[k.w / 50, k.h / 50, 0.06]} />
              <meshStandardMaterial
                color={k.blue ? "#2e678a" : "#a9b5b5"}
                roughness={0.4}
              />
            </mesh>
            <mesh position={[0, 0, 0.035]} geometry={buttonFaces[i]}>
              <meshBasicMaterial map={texture} toneMapped={false} />
            </mesh>
          </group>
        ))}
        {panelTerminals.map((t) => (
          <group key={t.label} position={panelPoint(t.x, t.y, 0.085)}>
            <mesh position={[0, 0, 0.025]}>
              <torusGeometry args={[t.r / 50, 0.027, 10, 40]} />
              <meshStandardMaterial
                color="#a7afb0"
                metalness={0.8}
                roughness={0.28}
              />
            </mesh>
            <mesh position={[0, 0, 0.055]}>
              <torusGeometry args={[t.r / 65, 0.052, 12, 40]} />
              <meshStandardMaterial
                color={t.red ? "#962632" : "#212a31"}
                roughness={0.45}
              />
            </mesh>
            <mesh position={[0, 0, 0.03]}>
              <circleGeometry args={[t.r / 90, 32]} />
              <meshBasicMaterial color="#060c10" />
            </mesh>
          </group>
        ))}
        {[-4.6, 4.6].map((x) => (
          <group key={x} position={[x, -2.59, -0.6]}>
            <mesh>
              <boxGeometry args={[1.15, 0.36, 1.1]} />
              <meshStandardMaterial color="#6d94ad" roughness={0.55} />
            </mesh>
            {Array.from({ length: 8 }, (_, i) => (
              <mesh key={i} position={[-0.48 + i * 0.137, 0, 0.57]}>
                <boxGeometry args={[0.024, 0.28, 0.012]} />
                <meshStandardMaterial color="#466b84" />
              </mesh>
            ))}
          </group>
        ))}
      </group>
    </>
  );
}
export function GS200Model(props: Props) {
  const root = useRef<HTMLDivElement>(null);
  const [cuePositions, setCuePositions] = useState<Record<number, number>>({});
  const sequence = cues[props.lesson] ?? cues[0]!;
  const position = cuePositions[props.lesson] ?? 0;
  // Index of the scripted key the ring points at. Pressing that key moves the
  // script exactly one key forward, so repeated keys are each pointed at.
  let cueIndex = position;
  const s = props.state;
  if (
    sequence[position] === "numlock" &&
    ((props.lesson === 1 && s.numLock) || (props.lesson === 3 && !s.numLock))
  )
    cueIndex = position + 1;
  let cue = sequence[cueIndex];
  // Range is chosen from the instrument state, so repeated RANGE ▲ presses
  // (or a range already changed before this lesson) always point correctly.
  if (props.lesson === 2)
    cue = s.range < 200 ? "range-up" : s.range > 200 ? "range-down" : undefined;
  if (props.lesson === 4)
    cue = s.level < 140 ? (s.numLock ? "numlock" : "up-2") : undefined;
  if (props.lesson === 5) {
    cue = s.numLock
      ? "numlock"
      : s.level < 140
        ? "up-2"
        : s.level < 140.3
          ? "up-3"
          : s.level < 140.33
            ? "up-4"
            : s.level > 140.33
              ? "down-4"
              : undefined;
  }
  if (props.lesson === 6)
    cue =
      s.output &&
      s.range === 200 &&
      Math.abs(s.level - 140.33) < 0.000001 &&
      !s.rangeAccident
        ? "range-down"
        : undefined;
  if ([1, 2].includes(props.lesson) && s.output) {
    if (s.level > 0) {
      const digit = dcDigits(s).findIndex(
        (v) => v <= Math.min(s.level, s.step),
      );
      cue = s.numLock ? "numlock" : `down-${digit < 0 ? 5 : digit}`;
    } else cue = "output";
  }
  if (s.remote) cue = "esc";
  if (!s.power) cue = "power";
  useGSAP(
    () => {
      const key = root.current?.querySelector<HTMLElement>(
          `[data-panel-key="${cue}"]`,
        ),
        ring = root.current?.querySelector<HTMLElement>(".gs200-cue");
      if (key && ring) {
        ring.style.left = key.style.left;
        ring.style.top = key.style.top;
      }
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.fromTo(
          ".gs200-pulse",
          { scale: 0.65, opacity: 0.85 },
          {
            scale: 1.7,
            opacity: 0,
            duration: 1.55,
            repeat: -1,
            ease: "power1.out",
            stagger: 0.45,
          },
        );
      });
      return () => mm.revert();
    },
    { scope: root, dependencies: [cue], revertOnUpdate: true },
  );
  const press = (id: string, repeat = false) => {
    const action: DcAction =
      props.lesson === 6 && id === "range-down"
        ? { type: "range-accident" }
        : repeat
          ? {
              type: "repeat-key",
              value: id,
              ceiling:
                props.lesson === 4
                  ? 140
                  : props.lesson === 5 && id === "up-3"
                    ? 140.3
                    : props.lesson === 5 && id === "up-4"
                      ? 140.33
                      : undefined,
            }
          : { type: "key", value: id };
    const result = dcReducer(props.state, action);
    props.dispatch(action);
    const blocked = [
      "dcJumpBlocked",
      "remoteLocked",
      "rangeLocked",
      "dcCap",
      "rampDown",
      "invalidNumber",
      "zeroOnFirst",
      "fixedLimit",
      "accidentPrerequisite",
    ].includes(result.note);
    if (
      id === cue &&
      id === sequence[cueIndex] &&
      props.state.power &&
      !blocked
    )
      setCuePositions((p) => ({ ...p, [props.lesson]: cueIndex + 1 }));
    if (!blocked && stepDone(props.lesson, result, id)) props.onAdvance?.();
  };
  const latest = useRef(props),
    perform = useRef(press),
    repeated = useRef(false);
  const hold = useRef<{
    delay: ReturnType<typeof setTimeout> | null;
    timer: ReturnType<typeof setInterval> | null;
  }>({ delay: null, timer: null });
  useEffect(() => {
    latest.current = props;
    perform.current = press;
  });
  const stopHold = useCallback(() => {
    if (hold.current.delay) clearTimeout(hold.current.delay);
    if (hold.current.timer) clearInterval(hold.current.timer);
    hold.current = { delay: null, timer: null };
  }, []);
  useEffect(() => {
    const hidden = () => {
      if (document.hidden) stopHold();
    };
    window.addEventListener("blur", stopHold);
    document.addEventListener("visibilitychange", hidden);
    return () => {
      stopHold();
      window.removeEventListener("blur", stopHold);
      document.removeEventListener("visibilitychange", hidden);
    };
  }, [stopHold]);
  useEffect(
    () => () => stopHold(),
    [props.lesson, props.state.remote, stopHold],
  );
  const beginHold = (id: string) => {
    stopHold();
    repeated.current = false;
    const current = latest.current;
    if (
      current.state.remote ||
      current.state.numLock ||
      current.state.screen !== "source" ||
      !current.state.output ||
      !/^up-|^down-/.test(id) ||
      (current.state.mode === "current" &&
        dcDigits(current.state)[Number(id.split("-")[1])]! > dcMaxCurrentStep)
    )
      return;
    const tick = () => {
      const now = latest.current;
      if (
        !now.state.power ||
        !now.state.output ||
        now.state.remote ||
        now.state.numLock ||
        now.lesson !== current.lesson ||
        (now.lesson === 4 && now.state.level >= 140) ||
        (now.lesson === 5 &&
          ((id === "up-3" && now.state.level >= 140.3) ||
            (id === "up-4" && now.state.level >= 140.33)))
      ) {
        stopHold();
        return;
      }
      repeated.current = true;
      perform.current(id, true);
    };
    hold.current.delay = setTimeout(() => {
      tick();
      hold.current.timer = setInterval(tick, 50);
    }, 350);
  };
  const clickKey = (id: string, detail: number) => {
    if (detail > 0 && repeated.current) {
      repeated.current = false;
      return;
    }
    press(id);
  };
  const r = dcReadout(props.state);
  return (
    <div
      className="gs200-viewer"
      ref={root}
      data-power={props.state.power ? "on" : "off"}
      data-numlock={props.state.numLock ? "on" : "off"}
      data-entry={props.state.entry ?? ""}
      data-remote={props.state.remote ? "remote" : "local"}
      data-range={props.state.range}
      data-limit={props.state.limit}
      data-target={props.state.target}
      data-screen={props.state.screen}
      data-accident={props.state.rangeAccident ? "true" : "false"}
    >
      {props.fallback ? (
        <div className="gs200-vector-fallback">
          <img
            src="/instruments/dc-source.png"
            alt={props.zh ? "GS200 實機照片" : "GS200 reference photograph"}
          />
        </div>
      ) : (
        <Canvas
          orthographic
          frameloop="demand"
          dpr={[1, 1.75]}
          camera={{ position: [0, 0, 16], near: 0.1, far: 60, zoom: 70 }}
          gl={{ antialias: true, alpha: true }}
          aria-label={
            props.zh ? "GS200 正面互動模型" : "GS200 interactive front model"
          }
          onCreated={({ gl }) => {
            gl.domElement.dataset.modelReuse = "GS200Front";
          }}
        >
          <FrontScene {...props} />
        </Canvas>
      )}
      {!props.fallback && (
        <div className="gs200-key-layer">
          {panelKeys.map((k) => (
            <button
              key={k.id}
              data-panel-key={k.id}
              className={"gs200-key" + (k.id === cue ? " is-guided" : "")}
              aria-label={
                k.id.startsWith("up-") || k.id.startsWith("down-")
                  ? `${props.state.numLock ? (props.zh ? "數字鍵" : "Key") : "Digit"} ${k.label}`
                  : k.label
              }
              aria-pressed={
                k.id === "power"
                  ? props.state.power
                  : k.id === "numlock"
                    ? props.state.numLock
                    : k.id === "output"
                      ? props.state.output
                      : undefined
              }
              aria-disabled={
                props.state.mode === "current" &&
                !props.state.numLock &&
                props.state.screen === "source" &&
                /^(up|down)-/.test(k.id) &&
                dcDigits(props.state)[Number(k.id.split("-")[1])]! >
                  dcMaxCurrentStep
              }
              title={
                props.state.mode === "current" &&
                !props.state.numLock &&
                /^(up|down)-/.test(k.id) &&
                dcDigits(props.state)[Number(k.id.split("-")[1])]! >
                  dcMaxCurrentStep
                  ? props.zh
                    ? "教學模式：單次最多 1 mA，請使用第三位的 1 mA 鍵"
                    : "Trainer: maximum 1 mA per action; use the third digit key"
                  : k.label
              }
              onPointerDown={(e) => {
                beginHold(k.id);
                e.currentTarget.setPointerCapture(e.pointerId);
              }}
              onPointerUp={stopHold}
              onPointerCancel={stopHold}
              onLostPointerCapture={stopHold}
              onClick={(e) => clickKey(k.id, e.detail)}
              style={{ left: k.x / 6 + "%", top: k.y / 2.44 + "%" }}
            />
          ))}
        </div>
      )}
      {!props.fallback && cue && (
        <div className="gs200-cue" data-cue-key={cue} aria-hidden="true">
          <i className="gs200-pulse" />
          <i className="gs200-pulse" />
          <i className="gs200-pulse-core" />
        </div>
      )}
      <output
        className="gs200-accessible-readout"
        data-testid="dc-readout"
        aria-live="polite"
      >
        {props.state.power
          ? `${r.value} ${r.unit} · OUTPUT ${props.state.output ? "ON" : "OFF"}`
          : "POWER OFF"}
      </output>
      {props.fallback && (
        <div className="gs200-fallback-keys">
          {panelKeys.map((k) => (
            <button
              key={k.id}
              onClick={(e) => clickKey(k.id, e.detail)}
              onPointerDown={() => beginHold(k.id)}
              onPointerUp={stopHold}
              onPointerCancel={stopHold}
              aria-label={k.label}
            >
              {k.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
