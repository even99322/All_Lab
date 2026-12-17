import {
  equipmentFocusPose,
  equipmentPullOffset,
  equipmentUnits,
  equipmentSizes,
  pullStages,
} from "./config/equipment";
import { instrumentOverviewOpacity } from "./config/instruments";
import { poles } from "./config/poles";
import {
  Vector3,
  PerspectiveCamera,
  PMREMGenerator,
  Mesh,
  TubeGeometry,
  CatmullRomCurve3,
  MeshLambertMaterial,
  type Group,
  type Scene,
  type WebGLRenderer,
  type Camera,
} from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import type { RefObject } from "react";
import { dimensions as D, yigCenterY } from "./config/dimensions";
import { samplePose, type ScenePose, type SceneRuntime } from "./config/stages";
import type { SceneResources } from "./resources";
import { framing, openingCopyVisibility, openingFit } from "./config/framing";
import { quantum } from "./config/quantum";
import { microwaveCableCurve } from "./config/transmission";

type SceneRefs = {
  external: RefObject<Group | null>;
  positioner: RefObject<Group | null>;
  upperHousing: RefObject<Group | null>;
  lowerHousing: RefObject<Group | null>;
  upperPole: RefObject<Group | null>;
  lowerPole: RefObject<Group | null>;
};
/** Imperative GPU state belongs here, not in React render/state. */
export class SceneController {
  target = new Vector3(0, -0.45, 0);
  private desiredCamera = new Vector3();
  private desiredTarget = new Vector3();
  private projected = new Vector3();
  private fitCamera = new PerspectiveCamera();
  private anchors: Record<string, [number, number, number]> = {
    ...quantum.labels,
    magnet: [D.housing.width / 2, D.housing.centerY, 0.3],
    upperPole: [D.pole.radius, 0, 0],
    lowerPole: [D.pole.radius, 0, 0],
    waveguide: [1.5, 0.06, 0.38],
    yig: [D.yig.positionsX[0], yigCenterY, 0],
    holder: [D.positioning.x - 0.3, yigCenterY, D.positioning.z],
  };
  constructor(
    private camera: PerspectiveCamera,
    private gl: WebGLRenderer,
    private resources: SceneResources,
    private refs: SceneRefs,
  ) {}
  /** Rightmost edge of the opening title text, as a fraction of the canvas. */
  private titleReserve() {
    const canvas = this.gl.domElement;
    const copy = canvas.closest(".setup-layout")?.querySelector(".setup-copy");
    const bounds = canvas.getBoundingClientRect();
    if (!copy || bounds.width <= 0 || typeof document === "undefined") return 0;
    const range = document.createRange();
    if (typeof range.getBoundingClientRect !== "function") return 0;
    const walker = document.createTreeWalker(copy, NodeFilter.SHOW_TEXT);
    let right = -Infinity;
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (!node.textContent?.trim()) continue;
      range.selectNodeContents(node);
      const rect = range.getBoundingClientRect();
      if (rect.width > 0) right = Math.max(right, rect.right);
    }
    return Number.isFinite(right)
      ? Math.max(0, Math.min(1, (right - bounds.left) / bounds.width))
      : 0;
  }
  /** Keep the opening overview out from under the title (landscape only). */
  private openingTitleFit(
    pose: ReturnType<typeof samplePose>,
    frame: ReturnType<typeof framing>,
    width: number,
    height: number,
  ) {
    const reserve = this.titleReserve();
    if (reserve <= 0) return { scale: 1, shift: 0 };
    const camera = this.fitCamera;
    const factor = Math.max(1, (0.98 + 0.62 * pose.effects) / (width / height));
    camera.fov = pose.fov;
    camera.aspect = width / height;
    camera.position.set(
      pose.target[0] + (pose.camera[0] - pose.target[0]) * factor,
      pose.target[1] + (pose.camera[1] - pose.target[1]) * factor,
      pose.target[2] + (pose.camera[2] - pose.target[2]) * factor,
    );
    camera.lookAt(...pose.target);
    camera.setViewOffset(
      width,
      height,
      frame.offsetX,
      frame.offsetY,
      width,
      height,
    );
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld(true);
    let min = Infinity,
      max = -Infinity;
    for (const unit of equipmentUnits) {
      const [w, h, d] = equipmentSizes[unit.kind];
      const cos = Math.cos(unit.yaw),
        sin = Math.sin(unit.yaw);
      for (const sx of [-0.5, 0.5])
        for (const sy of [-0.5, 0.5])
          for (const sz of [-0.5, 0.5]) {
            this.projected
              .set(
                unit.position[0] + cos * sx * w + sin * sz * d,
                unit.position[1] + sy * h,
                unit.position[2] - sin * sx * w + cos * sz * d,
              )
              .project(camera);
            const x = (this.projected.x + 1) / 2;
            min = Math.min(min, x);
            max = Math.max(max, x);
          }
    }
    return openingFit(min, max, frame.x, reserve);
  }
  /** Phone label columns end above the stage caption instead of covering it. */
  private mobileLabelBottom(height: number) {
    const fallback = height - 157;
    const canvas = this.gl.domElement;
    const caption = canvas
      .closest(".setup-layout")
      ?.querySelector(".setup-caption");
    if (!caption) return fallback;
    const top =
      caption.getBoundingClientRect().top - canvas.getBoundingClientRect().top;
    return top > 260 ? Math.min(fallback, top - 18) : fallback;
  }
  /**
   * Pull-out timing: about 1.1 s out and a little quicker back in; instant
   * for reduced motion and for the photo-only Code Generator. Returns true
   * while it is still moving.
   */
  advancePull(runtime: SceneRuntime, delta: number) {
    if (runtime.focusedEquipment) runtime.pullId = runtime.focusedEquipment;
    const goal = runtime.focusedEquipment ? 1 : 0;
    const dt = Math.min(delta, 0.05);
    if (runtime.reducedMotion || runtime.pullId === "code-generator")
      runtime.focusPull = goal;
    else if (runtime.focusPull < goal)
      runtime.focusPull = Math.min(goal, runtime.focusPull + dt / 1.1);
    else if (runtime.focusPull > goal)
      runtime.focusPull = Math.max(goal, runtime.focusPull - dt / 0.85);
    if (runtime.focusPull === 0) runtime.pullId = null;
    return runtime.focusPull !== goal;
  }
  step(
    runtime: SceneRuntime,
    delta: number,
    width: number,
    height: number,
    orbitActive: boolean,
  ) {
    const pulling = !!runtime.pullId && runtime.pullId !== "code-generator";
    // 0 on the bench, 1 framed on the pulled-out unit
    const focusMix = pulling
      ? pullStages(runtime.focusPull).camera
      : runtime.focusedEquipment
        ? 1
        : 0;
    const pose = pulling
      ? pulledPose(runtime, width / height)
      : runtime.focusedEquipment
        ? equipmentFocusPose(runtime.focusedEquipment, width / height)
        : samplePose(runtime.progress);
    const frame = framing(pose, width, height, orbitActive);
    let fit = { scale: 1, shift: 0 };
    const copyVisibility = openingCopyVisibility(runtime.progress);
    if (
      focusMix < 1 &&
      !orbitActive &&
      copyVisibility > 0 &&
      width >= 700 &&
      width > height
    ) {
      const raw = this.openingTitleFit(pose, frame, width, height);
      const keep = copyVisibility * (1 - focusMix);
      fit = {
        scale: 1 + (raw.scale - 1) * keep,
        shift: raw.shift * keep,
      };
    }
    this.camera.setViewOffset(
      width,
      height,
      frame.offsetX - width * fit.shift,
      frame.offsetY,
      width,
      height,
    );
    this.anchors.holder =
      runtime.progress < 0.12 || runtime.progress > 1.16
        ? [D.positioning.x + 0.35, -0.7, D.positioning.z]
        : [D.holder.clampX, yigCenterY, D.holder.clampZ];
    if (runtime.playing && !runtime.reducedMotion) {
      runtime.time += Math.min(delta, 0.05);
      // the unit only starts turning once it is fully pulled out
      if (
        runtime.focusedEquipment &&
        runtime.focusedEquipment !== "code-generator" &&
        runtime.focusPull >= 1
      )
        runtime.inspectionTime += Math.min(delta, 0.05);
    }
    if (!orbitActive) {
      const overviewFactor =
        Math.max(1, (0.98 + 0.62 * pose.effects) / (width / height)) *
        (width < 700
          ? 1 + 0.3 * instrumentOverviewOpacity(runtime.progress)
          : 1);
      const factor = mixN(overviewFactor, 1, focusMix) / fit.scale;
      this.desiredTarget.set(...pose.target);
      this.desiredCamera.set(
        pose.target[0] + (pose.camera[0] - pose.target[0]) * factor,
        pose.target[1] + (pose.camera[1] - pose.target[1]) * factor,
        pose.target[2] + (pose.camera[2] - pose.target[2]) * factor,
      );
      const amount = runtime.reducedMotion
        ? 1
        : 1 - Math.exp(-Math.min(delta, 0.1) * 10);
      this.camera.position.lerp(this.desiredCamera, amount);
      this.target.lerp(this.desiredTarget, amount);
      this.camera.fov += (pose.fov - this.camera.fov) * amount;
      this.camera.updateProjectionMatrix();
      this.camera.lookAt(this.target);
      if (
        !runtime.reducedMotion &&
        this.camera.position.distanceToSquared(this.desiredCamera) > 0.00001
      )
        runtime.invalidate();
    }
    const materials = this.resources.materials;
    materials.frame.opacity =
      materials.table.opacity =
      materials.externalDark.opacity =
      materials.readout.opacity =
        pose.externalOpacity;
    materials.housing.opacity = materials.housingSeam.opacity =
      pose.housingOpacity;
    materials.poles.opacity = pose.poleOpacity;
    const mountFade =
      focusMix >= 1
        ? 0
        : runtime.progress > 1
          ? 1 - Math.max(0, Math.min(1, (runtime.progress - 1) / 0.24))
          : Math.max(0, Math.min(1, (runtime.progress - 0.56) / 0.22));
    const mountOpacity = 1 - mountFade * mountFade * (3 - 2 * mountFade);
    materials.stageMetal.opacity =
      materials.stageBody.opacity =
      materials.stageDark.opacity =
        mountOpacity;
    materials.cradle.opacity = mountOpacity;
    materials.cradle.depthWrite = mountOpacity > 0.85;
    materials.retainer.opacity = mountOpacity * 0.38;
    materials.floor.opacity = pose.externalOpacity * 0.24;
    materials.floor.depthWrite = false;
    materials.stageMetal.depthWrite =
      materials.stageBody.depthWrite =
      materials.stageDark.depthWrite =
        mountOpacity > 0.85;
    if (this.refs.positioner.current)
      this.refs.positioner.current.visible = mountOpacity > 0.002;
    materials.frame.depthWrite =
      materials.table.depthWrite =
      materials.externalDark.depthWrite =
      materials.readout.depthWrite =
        pose.externalOpacity > 0.85;
    materials.housing.depthWrite = materials.housingSeam.depthWrite =
      pose.housingOpacity > 0.85;
    materials.poles.depthWrite = pose.poleOpacity > 0.85;
    if (this.refs.external.current)
      this.refs.external.current.visible = pose.externalOpacity > 0.002;
    const move = (ref: RefObject<Group | null>, y: number, opacity: number) => {
      if (ref.current) {
        ref.current.position.y = y;
        ref.current.visible = opacity > 0.002;
      }
    };
    move(
      this.refs.upperHousing,
      poles.upper.housingY + pose.explode * 0.5,
      pose.housingOpacity,
    );
    move(
      this.refs.lowerHousing,
      poles.lower.housingY - pose.explode * 0.5,
      pose.housingOpacity,
    );
    move(
      this.refs.upperPole,
      poles.upper.centerY + pose.explode * D.pole.explodedTravel,
      pose.poleOpacity,
    );
    move(
      this.refs.lowerPole,
      poles.lower.centerY - pose.explode * D.pole.explodedTravel,
      pose.poleOpacity,
    );
    this.anchors.upperPole![1] =
      poles.upper.centerY +
      pose.explode * D.pole.explodedTravel -
      poles.upper.length / 2;
    this.anchors.lowerPole![1] =
      poles.lower.centerY -
      pose.explode * D.pole.explodedTravel +
      poles.lower.length / 2;
    for (const [key, point] of Object.entries(this.anchors)) {
      const element = runtime.annotations.get(key);
      if (!element) continue;
      this.projected.set(...point).project(this.camera);
      const visible =
        this.projected.z > -1 &&
        this.projected.z < 1 &&
        Math.abs(this.projected.x) <
          (key.startsWith("quantum") ? 0.92 : 0.77) &&
        Math.abs(this.projected.y) < 0.86;
      element.dataset.visible = String(visible);
      element.dataset.align =
        !key.startsWith("quantum") && this.projected.x > 0.25
          ? "left"
          : "right";
      element.style.transform =
        "translate(" +
        ((this.projected.x + 1) * width) / 2 +
        "px," +
        ((1 - this.projected.y) * height) / 2 +
        "px)";
    }
    if (!runtime.focusedEquipment) {
      const occupied: { x: number; y: number; w: number }[] = [];
      const candidates: {
        element: HTMLElement;
        x: number;
        y: number;
        w: number;
        ax: number;
        ay: number;
        visible: boolean;
      }[] = [];
      const mobileLabelBottom =
        width < 700 ? this.mobileLabelBottom(height) : height - 157;
      for (const unit of equipmentUnits) {
        const element = runtime.annotations.get("equipment-" + unit.id);
        if (!element) continue;
        const [, , d] = equipmentSizes[unit.kind];
        const radius =
          unit.kind === "electromagnet"
            ? 0
            : unit.kind === "computer"
              ? -0.22
              : d / 2 + 0.08;
        this.projected
          .set(
            unit.position[0] + Math.sin(unit.yaw) * radius,
            unit.position[1] + (unit.kind === "computer" ? 0.3 : 0),
            unit.position[2] + Math.cos(unit.yaw) * radius,
          )
          .project(this.camera);
        const labelWidth = Math.min(
          width - 24,
          Math.max(
            70,
            (element.textContent?.length ?? 12) * (width < 700 ? 5.3 : 6.2) +
              24,
          ),
        );
        const ax = ((this.projected.x + 1) * width) / 2,
          ay = ((1 - this.projected.y) * height) / 2;
        let x = Math.max(
          labelWidth / 2 + 12,
          Math.min(width - labelWidth / 2 - 12, ax),
        );
        let y = Math.max(88, Math.min(height - 170, ay - 20));
        if (width < 700) {
          const base = mobileLabelBottom - 4 * 42;
          const left = [
            "spectrum-analyzer",
            "dc-source",
            "vna",
            "rf-signal-generator-2",
            "rf-signal-generator-1",
          ].indexOf(unit.id);
          const right = [
            "electromagnet",
            "quantum-controller",
            "code-generator",
          ].indexOf(unit.id);
          x = width * (left >= 0 ? 0.25 : 0.75);
          y = left >= 0 ? base + left * 42 : base - 10 + right * 42;
        }
        candidates.push({
          element,
          x,
          y,
          w: labelWidth,
          ax,
          ay,
          visible: this.projected.z > -1 && this.projected.z < 1,
        });
      }
      candidates.sort((a, b) => a.y - b.y);
      // Labels stay above the bottom control bar on landscape screens.
      const lowestLabel = width < 700 ? Infinity : height - 130;
      for (const item of candidates) {
        const free = (y: number) =>
          !occupied.some(
            (p) =>
              Math.abs(p.x - item.x) < (p.w + item.w) / 2 + 8 &&
              Math.abs(p.y - y) < 40,
          );
        let y = item.y;
        for (let attempt = 0; attempt < 8; attempt++) {
          if (free(y)) break;
          y += 42;
        }
        if (y > lowestLabel) {
          for (let up = item.y - 42; up >= 88; up -= 42)
            if (free(up)) {
              y = up;
              break;
            }
        }
        occupied.push({ x: item.x, y, w: item.w });
        item.element.dataset.visible = String(item.visible);
        item.element.style.transform = `translate(${item.x}px,${y}px)`;
        const line = item.element.querySelector("line"),
          dot = item.element.querySelector("circle");
        line?.setAttribute("x2", String(item.ax - item.x));
        line?.setAttribute("y2", String(item.ay - y));
        dot?.setAttribute("cx", String(item.ax - item.x));
        dot?.setAttribute("cy", String(item.ay - y));
        item.element.dataset.anchorX = item.ax.toFixed(2);
        item.element.dataset.anchorY = item.ay.toFixed(2);
      }
      this.gl.domElement.dataset.focusedEquipment = "";
      this.gl.domElement.dataset.isolatedModelCount = "0";
    }
    if (runtime.focusedEquipment === "code-generator") {
      this.gl.domElement.dataset.focusedEquipment = "code-generator";
      this.gl.domElement.dataset.inspectionTime = "0";
      this.gl.domElement.dataset.inspectionRotation = "0";
      this.gl.domElement.dataset.isolatedModelCount = "0";
    }
    this.gl.domElement.dataset.sceneProgress = runtime.progress.toFixed(3);
    {
      this.gl.domElement.dataset.sceneProgress = runtime.progress.toFixed(3);
      this.gl.domElement.dataset.drawCalls = String(this.gl.info.render.calls);
      this.gl.domElement.dataset.camera = JSON.stringify(
        this.camera.position.toArray(),
      );
      this.gl.domElement.dataset.fieldTime = runtime.time.toFixed(3);
      this.gl.domElement.dataset.triangles = String(
        this.gl.info.render.triangles,
      );
    }
  }
}
const mixN = (a: number, b: number, t: number) => a + (b - a) * t;
/**
 * The camera during a pull-out: it stays on the bench while the unit slides
 * out, then moves in on the pulled-out position as the bench fades.
 */
function pulledPose(runtime: SceneRuntime, aspect: number): ScenePose {
  const overview = samplePose(runtime.progress);
  const id = runtime.pullId!;
  const { camera: t, fade } = pullStages(runtime.focusPull);
  const focus = equipmentFocusPose(id, aspect);
  const o = equipmentPullOffset(id);
  const shift = (v: readonly number[]) =>
    [v[0]! + o[0], v[1]! + o[1], v[2]! + o[2]] as ScenePose["camera"];
  const target = shift(focus.target),
    camera = shift(focus.camera);
  return {
    target: [0, 1, 2].map((k) =>
      mixN(overview.target[k]!, target[k]!, t),
    ) as ScenePose["target"],
    camera: [0, 1, 2].map((k) =>
      mixN(overview.camera[k]!, camera[k]!, t),
    ) as ScenePose["camera"],
    fov: mixN(overview.fov, focus.fov, t),
    externalOpacity: overview.externalOpacity * (1 - fade) + fade,
    housingOpacity: overview.housingOpacity * (1 - fade) + fade,
    poleOpacity: overview.poleOpacity * (1 - fade) + fade,
    explode: overview.explode * (1 - t),
    effects: overview.effects * (1 - fade),
    focusX: mixN(overview.focusX, focus.focusX, t),
  };
}
export function installEnvironment(scene: Scene, gl: WebGLRenderer) {
  const room = new RoomEnvironment();
  // Locally generated studio reflections, never presented as a lab photograph.
  let panel = 0;
  for (const object of room.children) {
    if (object.type === "InstancedMesh") object.visible = false;
    if (
      object instanceof Mesh &&
      object.material instanceof MeshLambertMaterial
    ) {
      panel++;
      object.visible = panel === 3 || panel === 4 || panel === 5;
      object.material.emissiveIntensity = panel === 4 ? 26 : 10;
      if (panel === 4) object.scale.set(5.5, 8, 0.08);
      if (panel === 3) object.scale.set(0.15, 7, 2.0);
    }
  }
  const generator = new PMREMGenerator(gl);
  const environment = generator.fromScene(room, 0.08);
  scene.environment = environment.texture;
  scene.environmentIntensity = 0.9;
  generator.dispose();
  room.dispose();
  return () => {
    scene.environment = null;
    environment.dispose();
  };
}
export function bindScene(
  runtime: RefObject<SceneRuntime>,
  gl: WebGLRenderer,
  invalidate: () => void,
  onFailure: () => void,
  scene: Scene,
  camera: Camera,
) {
  const driver = runtime.current;
  driver.invalidate = invalidate;
  const onLost = (event: Event) => {
    event.preventDefault();
    onFailure();
  };
  gl.domElement.addEventListener("webglcontextlost", onLost);
  const onCapture = (event: Event) => {
    const target = (event as CustomEvent<HTMLCanvasElement>).detail;
    if (!(target instanceof HTMLCanvasElement)) return;
    const context = target.getContext("2d");
    if (!context) return;
    // Copy synchronously after rendering; no persistent framebuffer overhead.
    if (
      target.dataset.previewMode === "apparatus" &&
      camera instanceof PerspectiveCamera
    ) {
      const hidden = [
        "overview-instruments",
        "additional-instruments",
        "microwave-cable-supports",
      ]
        .map((name) => scene.getObjectByName(name))
        .filter((item) => !!item);
      const visibility = hidden.map((item) => item.visible);
      // The isolated preview has no VNA: carry each existing blue cable out of
      // frame instead of exposing the ends left by hiding the instrument rack.
      const previewCables = ([-1, 1] as const).flatMap((side) => {
        const cable = scene.getObjectByName(
          side === -1 ? "microwave-cable-left" : "microwave-cable-right",
        );
        if (!(cable instanceof Mesh)) return [];
        const curve = microwaveCableCurve(side);
        const end = curve.getPoint(1);
        const tail = new CatmullRomCurve3([
          end,
          end.clone().add(curve.getTangent(1).multiplyScalar(0.65)),
          new Vector3(side * 5.1, -0.62, side === 1 ? -3.8 : 3.1),
          new Vector3(side * 14, -1.2, side === 1 ? -4.5 : 4.5),
        ]);
        const mesh = new Mesh(
          new TubeGeometry(tail, 64, 0.05, 8, false),
          cable.material,
        );
        mesh.name = "preview-microwave-tail";
        mesh.castShadow = true;
        return [mesh];
      });
      const previewCamera = camera.clone();
      previewCamera.clearViewOffset();
      previewCamera.aspect = gl.domElement.width / gl.domElement.height;
      previewCamera.fov = 43;
      previewCamera.position.set(5, 3.8, 10.8);
      previewCamera.lookAt(0, 0.75, 0);
      previewCamera.updateProjectionMatrix();
      try {
        hidden.forEach((item) => (item.visible = false));
        previewCables.forEach((item) => scene.add(item));
        gl.render(scene, previewCamera);
        context.drawImage(gl.domElement, 0, 0, target.width, target.height);
      } finally {
        previewCables.forEach((item) => {
          scene.remove(item);
          item.geometry.dispose();
        });
        hidden.forEach((item, index) => (item.visible = visibility[index]!));
        gl.render(scene, camera);
      }
    } else {
      gl.render(scene, camera);
      context.drawImage(gl.domElement, 0, 0);
    }
    target.dataset.frameCaptured = "true";
  };
  gl.domElement.addEventListener("qel:capture-canvas", onCapture);
  return () => {
    gl.domElement.removeEventListener("webglcontextlost", onLost);
    gl.domElement.removeEventListener("qel:capture-canvas", onCapture);
    driver.invalidate = () => undefined;
  };
}

export function setStudioAppearance(
  resources: SceneResources,
  appearance: "light" | "dark",
) {
  resources.materials.floor.color.set(
    appearance === "dark" ? "#000000" : "#c4b59f",
  );
}
