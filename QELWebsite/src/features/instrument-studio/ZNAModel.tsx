import { ZnaCourseGuide } from "./ZnaCourseGuide";
import {
  vnaLessons,
  acceptsCourseTask,
  courseCue,
  calibrationVideoPath,
} from "./vnaCourse";
import { useLessonProgress, vnaProgressPrefix } from "./progress";
import { znaSofttool, softtoolKeys } from "./znaSofttools";
import { ZnaSofttoolPanel } from "./ZnaSofttoolPanel";
import { ZnaFileGuide } from "./ZnaFileGuide";
import "./zna-softtools.css";
import { ZnaTraceControls } from "./ZnaTraceControls";
import { ZnaCalibrationPanel } from "./ZnaCalibrationPanel";
import { ZnaDelayPanel } from "./ZnaDelayPanel";
import { traceHeaders } from "./znaTracePlot";
import {
  traceFormats,
  traceData,
  traceValue,
  markerSample,
} from "./vnaTraceData";
import { activeZnaTrace, znaFieldUnit } from "./znaControls";
import type { ZnaField } from "./znaControls";
import { useEffect, useMemo, useRef, useState } from "react";
import gsap from "gsap";
import { useGSAP } from "@gsap/react";
gsap.registerPlugin(useGSAP);
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import {
  CanvasTexture,
  SRGBColorSpace,
  Vector3,
  OrthographicCamera,
  CubicBezierCurve3,
  TubeGeometry,
} from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { SceneBoundary } from "../experimental-setup/SceneBoundary";
import { drawZna, znaPoint } from "./znaPanel";
import {
  znaKeys,
  znaToolbar,
  znaMenuItems,
  operateZna,
  initialZnaUi,
  znaFieldValue,
  frequencyFields,
} from "./znaControls";
import type { ZnaUi, ZnaKey } from "./znaControls";
import { messages } from "./content";
import { initialVna, vnaReducer } from "./state";
import type { VnaState, VnaAction } from "./state";
type Props = {
  state: VnaState;
  dispatch: (a: VnaAction) => void;
  front: boolean;
  zh: boolean;
  light: boolean;
};
function updatePanel(texture: CanvasTexture, state: VnaState, ui: ZnaUi) {
  texture.image = drawZna(state, ui);
  texture.needsUpdate = true;
}
function fitZnaCamera(camera: import("three").Camera, zoom: number) {
  if (camera instanceof OrthographicCamera) {
    camera.zoom = zoom;
    camera.updateProjectionMatrix();
  }
}
function Scene({
  state,
  ui,
  front,
  keys,
  light,
  onFailure,
}: {
  state: VnaState;
  ui: ZnaUi;
  front: boolean;
  keys: ZnaKey[];
  light: boolean;
  onFailure: () => void;
}) {
  const { camera, gl, size, invalidate } = useThree();
  const texture = useMemo(() => {
    const t = new CanvasTexture(
      drawZna(initialVna, { ...initialZnaUi, power: true }),
    );
    t.colorSpace = SRGBColorSpace;
    t.anisotropy = 8;
    return t;
  }, []);
  const cableGeometries = useMemo(
    () =>
      [1, 3, 2, 4].map((_, i) => {
        const [x, y] = znaPoint(148 + i * 274, 683);
        return new TubeGeometry(
          new CubicBezierCurve3(
            new Vector3(x, y, 0.6),
            new Vector3(x - 0.15, y - 0.05, 1.35),
            new Vector3(x - 0.7, y - 0.5, 1.4),
            new Vector3(x - 1.0, y - 1.1, 1.3),
          ),
          28,
          0.075,
          10,
          false,
        );
      }),
    [],
  );
  const disposal = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (disposal.current) clearTimeout(disposal.current);
    return () => {
      disposal.current = setTimeout(() => {
        texture.dispose();
        cableGeometries.forEach((g) => g.dispose());
      }, 0);
    };
  }, [texture, cableGeometries]);
  useEffect(() => {
    updatePanel(texture, state, ui);
    invalidate();
  }, [state, ui, texture, invalidate]);
  useEffect(() => {
    camera.position.set(front ? 0 : 5, front ? 0 : 3, 20);
    camera.lookAt(0, -0.1, -0.15);
    fitZnaCamera(camera, Math.min(size.width / 13.9, size.height / 9.1));
    const orbit = new OrbitControls(camera, gl.domElement);
    orbit.target.set(0, -0.1, -0.15);
    orbit.enablePan = false;
    orbit.enableZoom = false;
    orbit.enableRotate = !front;
    orbit.minAzimuthAngle = -0.4;
    orbit.maxAzimuthAngle = 0.4;
    orbit.minPolarAngle = Math.PI * 0.34;
    orbit.maxPolarAngle = Math.PI * 0.59;
    orbit.update();
    const change = () => invalidate();
    orbit.addEventListener("change", change);
    invalidate();
    return () => {
      orbit.removeEventListener("change", change);
      orbit.dispose();
    };
  }, [front, camera, gl, size.width, size.height, invalidate]);
  useEffect(() => {
    const lost = (event: Event) => {
      event.preventDefault();
      onFailure();
    };
    gl.domElement.addEventListener("webglcontextlost", lost);
    return () => gl.domElement.removeEventListener("webglcontextlost", lost);
  }, [gl, onFailure]);
  const vector = useMemo(() => new Vector3(), []);
  useFrame(() => {
    // R3F renders after useFrame: update the current camera transform before
    // projecting DOM hit targets, rather than using the preceding frame.
    camera.updateMatrixWorld();
    const root = gl.domElement.closest(".zna-viewer");
    if (!root) return;
    const project = (x: number, y: number) => {
      vector.set(...znaPoint(x, y, 0.15)).project(camera);
      return [
        (vector.x * 0.5 + 0.5) * size.width,
        (-vector.y * 0.5 + 0.5) * size.height,
      ];
    };
    for (const k of keys) {
      const element = root.querySelector<HTMLElement>(
        `[data-zna-key="${k.id}"]`,
      );
      if (!element) continue;
      const a = project(k.x - k.w / 2, k.y - k.h / 2),
        b = project(k.x + k.w / 2, k.y + k.h / 2),
        center = project(k.x, k.y);
      element.style.left = center[0] + "px";
      element.style.top = center[1] + "px";
      element.style.width = Math.max(14, Math.abs(b[0]! - a[0]!)) + "px";
      element.style.height = Math.max(14, Math.abs(b[1]! - a[1]!)) + "px";
    }
  });
  return (
    <>
      <ambientLight intensity={light ? 1.8 : 1.4} />
      <directionalLight position={[-3, 6, 10]} intensity={2.7} />
      <directionalLight position={[8, 2, 4]} intensity={1.1} />
      <group name="ZNA-user-photo-front">
        <mesh position={[0, 0, -2.5]}>
          <boxGeometry args={[12.2, 7.95, 5]} />
          <meshStandardMaterial
            color="#aeb8bb"
            metalness={0.55}
            roughness={0.48}
          />
        </mesh>
        <mesh position={[0, 0, 0.02]}>
          <boxGeometry args={[12.12, 7.8, 0.12]} />
          <meshStandardMaterial
            color="#c5c9bf"
            metalness={0.5}
            roughness={0.35}
          />
        </mesh>
        <mesh position={[0, 0, 0.09]}>
          <planeGeometry args={[12, 7.7]} />
          <meshBasicMaterial map={texture} toneMapped={false} />
        </mesh>
        {[-6.18, 6.18].map((x) => (
          <group key={x}>
            <mesh position={[x, 0, 0.05]}>
              <boxGeometry args={[0.33, 7.75, 0.5]} />
              <meshStandardMaterial
                color="#527e9a"
                metalness={0.24}
                roughness={0.45}
              />
            </mesh>
            <mesh position={[x + (x < 0 ? -0.25 : 0.25), 0, 0.43]}>
              <boxGeometry args={[0.22, 5.6, 0.48]} />
              <meshStandardMaterial color="#395f7e" roughness={0.42} />
            </mesh>
            {[-3, 3].map((y) => (
              <mesh key={y} position={[x + (x < 0 ? -0.1 : 0.1), y, 0.43]}>
                <boxGeometry args={[0.48, 0.46, 0.5]} />
                <meshStandardMaterial color="#527e9a" />
              </mesh>
            ))}
          </group>
        ))}
        {[1, 3, 2, 4].map((n, i) => (
          <group key={n} position={znaPoint(148 + i * 274, 684, 0.18)}>
            <mesh>
              <torusGeometry args={[0.24, 0.07, 12, 36]} />
              <meshStandardMaterial
                color="#cbb366"
                metalness={0.85}
                roughness={0.25}
              />
            </mesh>
            <mesh position={[0, 0, 0.07]}>
              <torusGeometry args={[0.205, 0.035, 12, 36]} />
              <meshStandardMaterial
                color="#cbd5d8"
                metalness={0.95}
                roughness={0.18}
              />
            </mesh>
            <mesh position={[0, 0, 0.08]}>
              <circleGeometry args={[0.18, 32]} />
              <meshStandardMaterial color="#122233" metalness={0.7} />
            </mesh>
            <mesh position={[0, -0.03, 0.34]} rotation={[Math.PI / 2, 0, 0]}>
              <cylinderGeometry args={[0.16, 0.16, 0.44, 24]} />
              <meshStandardMaterial
                color="#aeb9bc"
                metalness={0.9}
                roughness={0.2}
              />
            </mesh>
          </group>
        ))}
        {cableGeometries.map((g, i) => (
          <mesh key={i} geometry={g}>
            <meshStandardMaterial color="#1269b8" roughness={0.44} />
          </mesh>
        ))}
        {[-4.9, 4.9].map((x) => (
          <mesh key={x} position={[x, -4.1, -0.75]}>
            <boxGeometry args={[1.02, 0.35, 1.3]} />
            <meshStandardMaterial color="#718491" roughness={0.5} />
          </mesh>
        ))}
      </group>
    </>
  );
}
const explanations: Record<string, [string, string]> = {
  power: [
    "按左下方 POWER／Standby，切換教學面板的開機狀態。",
    "Use the lower-left POWER / Standby key to switch the teaching panel.",
  ],
  ready: [
    "面板已開啟。選右側功能鍵，左側會展開對應 Softtool。",
    "Panel ready. A function key opens its softtool in the left application window.",
  ],
  standby: [
    "已進入待機，示範 RF 與掃描停止。此頁不模擬 Windows 關機程序。",
    "Standby. Demo RF and acquisition are stopped; the Windows shutdown procedure is not simulated.",
  ],
  powerFirst: ["先按 POWER 開啟面板。", "Press POWER to enable the panel."],
  remote: [
    "REMOTE 示範：設定鍵暫停操作。按左畫面的 Go to Local 接回手動控制。",
    "REMOTE demo: setting controls are locked. Select Go to Local in the left window to regain manual control.",
  ],
  remoteLocked: [
    "REMOTE 模式下請按 Go to Local。ESC 用來取消輸入，不代替 Go to Local。",
    "In REMOTE select Go to Local. ESC cancels an editor; it does not replace Go to Local.",
  ],
  local: [
    "已回 LOCAL，掃頻、功率和 RF 狀態保留。",
    "LOCAL restored. Frequency, power and RF state are retained.",
  ],
  escape: [
    "已取消未確認輸入、關閉目前選單；已確認的設定保留。",
    "Unconfirmed input canceled and menu closed; applied settings are retained.",
  ],
  selectField: [
    "先選 Start、Stop 或其他數值欄位，再按數字鍵。",
    "Select Start, Stop or another numeric field before entering digits.",
  ],
  edit: [
    "按數字鍵輸入；ENTER 確認、ESC 取消。頻率可用 GHz／MHz／kHz／Hz 確認。",
    "Enter individual digits. ENTER applies; ESC cancels. Confirm frequency using GHz / MHz / kHz / Hz.",
  ],
  applied: [
    "設定已確認，下一次掃描才更新已取得的曲線。",
    "Setting applied. A new sweep updates the acquired trace.",
  ],
  invalid: [
    "數值未套用：Start < Stop，示範窗口 4–8 GHz；功率 −40 到 0 dBm。Points、IF BW 和平均次數請依可選範圍輸入。",
    "Value not applied: Start < Stop, demo window 4–8 GHz and power −40…0 dBm. Use the offered points, IF BW and averaging ranges.",
  ],
  noVisibleTrace: [
    "先顯示至少一條 Trace，才能匯出它的資料。",
    "Show at least one trace to export data.",
  ],
  traceCap: ["最多顯示 8 條 Trace。", "Up to 8 traces are supported."],
  lastTrace: [
    "保留至少一條 Trace；可以隱藏它。",
    "Keep at least one trace; it can be hidden.",
  ],
  traceAdded: [
    "新 Trace 已加入疊圖。參數、格式與刻度可獨立調整。",
    "Trace added to the overlay with independent parameter, format and scale.",
  ],
  traceDeleted: ["已移除選取的 Trace。", "Selected trace removed."],
  traceSelected: ["目前編輯選取的 Trace。", "Now editing the selected trace."],
  delaySampling: [
    "取樣點數不足以判斷相位轉數，Auto Length 未套用。請增加 Points。",
    "Insufficient samples to resolve phase cycles; Auto Length was not applied. Increase Points.",
  ],
  delayBounds: [
    "輸入未套用：示範 Delay 限定 ±20 ns，Phase Offset 限定 ±360°。",
    "Value not applied: demo delay is limited to ±20 ns and phase offset to ±360°.",
  ],
  delayApplied: [
    "相位補償已套用到示範圖形。",
    "Phase compensation applied to demonstration graphics.",
  ],
  autoLength: [
    "依目前示範相位斜率估算接收埠延遲。",
    "Receiving-port delay estimated from the demonstration phase slope.",
  ],
  "tb-undo": ["已還原上一個操作。", "Previous operation restored."],
  "tb-redo": ["已重做上一個操作。", "Operation reapplied."],
  noHistory: ["沒有可還原／重做的操作。", "No operation to undo / redo."],
  zoom: [
    "圖表顯示放大兩倍；掃頻範圍與量測點數保留。",
    "Graph display magnified ×2; sweep range and point count retained.",
  ],
  resetZoom: ["已恢復圖表完整顯示。", "Full graph display restored."],
  deleteTrace: [
    "已隱藏目前 Trace。到 Meas 選擇 S 參數可重新顯示。",
    "Trace hidden. Select an S-parameter in Meas to restore it.",
  ],
  diagramSaved: [
    "已保存標示為非實測的示範畫面 PNG。",
    "Demonstration PNG saved with a non-measurement label.",
  ],
  "tb-windows": [
    "真機此圖示開啟 Windows Start 選單；網頁展示功能位置，不啟動作業系統。",
    "On hardware this opens Windows Start; this web preview shows its location without launching an operating system.",
  ],
  "tb-scpi": [
    "SCPI Recorder 可記錄操作對應的遠端命令；此版展示入口，不連接控制器或執行命令。",
    "SCPI Recorder records commands corresponding to operations; this edition previews its entry without a controller connection or command execution.",
  ],
  clear: ["已清除本頁的操作提示。", "Operation feedback cleared."],
  memory: [
    "已保存目前曲線到記憶軌跡，橘色曲線保持原資料。",
    "Current trace stored in memory; the orange trace retains its original data.",
  ],
  display: [
    "示範畫面已重新繪製；沒有取得新的量測。",
    "Example display redrawn without a new acquisition.",
  ],
  abc: [
    "abc 是文字鍵盤切換。可在下方 File Print 的檔名欄位練習文字輸入；數值設定仍用數字鍵。",
    "abc switches to text entry. Practice text entry in the File Print filename field below; numeric settings use the keypad.",
  ],
  usb: [
    "前面板共有三個 USB 接口，用於外接鍵盤、滑鼠或儲存裝置。此模型不存取電腦的 USB 裝置。",
    "Three front USB ports support keyboards, mice or storage. This model does not access computer USB devices.",
  ],
  port: [
    "四埠實機依照片排列 1、3、2、4。S21 是 Port 1 激發、Port 2 接收；本版曲線由程式生成。",
    "The photographed four-port order is 1, 3, 2, 4. S21 excites Port 1 and receives at Port 2; this edition generates demonstration traces.",
  ],
  markerUnavailable: [
    "Set to Marker 需要已選取的頻率欄位。",
    "Set to Marker requires a selected frequency field.",
  ],
  "Frequency Conversion": [
    "Frequency Conversion 的工作區用來指定 RF／LO／IF 關係；此版顯示功能頁，不生成混頻器量測。",
    "Frequency Conversion defines RF / LO / IF relationships. This edition previews the workspace without mixer measurements.",
  ],
  "Spectrum (option)": [
    "Spectrum 功能需要相應選配。照片無法確認安裝狀態，這裡僅顯示功能說明。",
    "Spectrum requires the applicable option. Its installation is not established by the photograph; this is a feature preview.",
  ],
  "De-embedding": [
    "Offset Embed 可把纜線、治具與網路模型加入或移除量測參考面。此版不套用真實 S2P 去嵌入資料。",
    "Offset Embed shifts reference planes using cable, fixture and network models. Real S2P de-embedding is not applied here.",
  ],
  "Channel Manager": [
    "Channel Manager 管理通道名稱、掃頻條件與指派的 Trace。本版操作使用 Channel 1。",
    "Channel Manager manages names, sweep settings and assigned traces. This edition operates on Channel 1.",
  ],
  "Channel 2": [
    "新增通道的功能預覽；本版共用一個 Channel 1 量測工作區。",
    "Additional-channel feature preview. This edition uses one Channel 1 measurement workspace.",
  ],
  "S-parameter": [
    "一般 S 參數模式：Meas 選 S11／S21／S12／S22，掃頻與功率在 Channel 設定。",
    "Standard S-parameter mode: Meas selects S11 / S21 / S12 / S22; Channel defines sweep and power.",
  ],
  "Two-port DUT": [
    "此範例使用 Port 1／Port 2。量測類型、端口與校正設定必須對應實際待測物。",
    "This example uses Port 1 / Port 2. Measurement, port and calibration settings must match the DUT.",
  ],
  Applications: [
    "Applik 開啟應用與量測工作流程，實機可用內容取決於韌體及選配。",
    "Applik opens application workflows; installed firmware and options determine the available functions.",
  ],
  "Instrument information": [
    "ROHDE & SCHWARZ ZNA · 四埠 · 照片標示 10 MHz–26.5 GHz。此頁僅是互動示範。",
    "ROHDE & SCHWARZ ZNA · four ports · photographed label 10 MHz–26.5 GHz. This page is an interactive demonstration.",
  ],
  "Dual Window": [
    "目前是雙視窗：左側量測／Softtools；右側功能鍵與數值編輯器。",
    "Dual window: measurement / softtools on the left; function keys and numeric editor on the right.",
  ],
  "User menu information": [
    "User Menu 是自訂操作入口。此版保留面板位置並展示功能說明。",
    "User Menu provides custom operation shortcuts. This edition retains its panel position and previews the feature.",
  ],
};
const descriptions: Record<string, [string, string]> = {
  Meas: [
    "選擇待顯示的 S 參數，下一次 Single 取得新曲線。",
    "Choose an S-parameter. Single acquires the new trace.",
  ],
  Format: [
    "為目前選取的 Trace 設定 dB Mag、Phase、Unwrap Phase、Smith、Polar、Imag、Real 或延遲格式。",
    "Set the active trace to dB Mag, Phase, Unwrap Phase, Smith, Polar, Phase Delay or Group Delay.",
  ],
  Stimulus: [
    "Start／Stop 或 Center／Span 定義頻率窗口。選欄位後，右側數字鍵可直接輸入；ENTER 套用、ESC 取消。",
    "Start / Stop or Center / Span defines the frequency window. Select a field, then use the keypad; ENTER applies and ESC cancels.",
  ],
  "Electrical Delay": [
    "設定各埠單程電氣延遲，並比較補償前後相位。",
    "Set one-way port electrical delay and compare phase before and after compensation.",
  ],
  Scale: [
    "Scale/Div 與 Reference 改變縱軸範圍，Auto Scale 將示範曲線放回可見範圍。",
    "Scale/Div and Reference change the vertical axis; Auto Scale returns the example to view.",
  ],
  "Trace Config": [
    "Data → Memory 保存目前示範曲線，同色虛線可與新掃描比較。",
    "Data → Memory stores the current example as a dashed comparison trace.",
  ],
  Line: [
    "顯示水平 Limit 線，練習參考線位置與開關；這不是待測物的合格規格。",
    "Show a horizontal limit and practice its position and toggle. This is not a DUT acceptance specification.",
  ],
  Marker: [
    "設定 Marker 的頻率或搜尋示範曲線最小值。",
    "Set a marker frequency or find the demonstration minimum.",
  ],
  "Pwr Bw Avg": [
    "Source Power、IF Bandwidth 和 Averages 分開設定。RF Off All Channels 與 Hold 是不同操作。",
    "Set Source Power, IF Bandwidth and Averages separately. RF Off All Channels is distinct from Hold.",
  ],
  Sweep: [
    "Points 設定取樣點數；Single 一次、Continuous 連續、Hold 暫停取樣。Hold 保留 RF。",
    "Points defines sampling; Single acquires once, Continuous repeats and Hold pauses acquisition. Hold retains RF.",
  ],
  Cal: [
    "七個 TOSM／SOLT 標準件只記錄虛擬練習；Apply 不會產生真實校正係數。",
    "Seven TOSM / SOLT standards record virtual actions only; Apply produces no real calibration coefficients.",
  ],
  "Channel Config": [
    "通道管理畫面顯示目前通道、頻率窗口與指定的 Trace。",
    "Channel management shows the current channel, frequency window and assigned trace.",
  ],
  Mode: [
    "選擇量測模式。進階模式展開功能說明，是否能使用須核對實機選配。",
    "Choose a measurement mode. Advanced modes show feature details; verify installed options on hardware.",
  ],
  "File Print": [
    "File 說明實機如何儲存與載入校正、Phase Delay 補償及量測設定；本課程不用操作電腦檔案。",
    "File explains saving and recalling calibration, phase-delay compensation and measurement setups on the instrument. No computer file action is required.",
  ],
  Preset: [
    "Preset 會重設本頁 VNA 設定、停止掃描及關閉示範 RF；先確認再執行。",
    "Preset resets this VNA example, stops acquisition and disables demo RF; confirm before applying.",
  ],
};
export function ZNAModel(props: Props) {
  const [ui, setUi] = useState<ZnaUi>({
    ...initialZnaUi,
    power: true,
    info: "ready",
  });
  const [completed, setProgress] = useLessonProgress();
  const [course, setCourse] = useState(() => ({
    lesson: Math.max(
      0,
      vnaLessons.findIndex(
        (_, i) => !completed.includes(`${vnaProgressPrefix}-${i}`),
      ),
    ),
    task: 0,
  }));
  const [fileTopic, setFileTopic] = useState<"save" | "recall" | "overview">(
    "overview",
  );
  const [courseNotice, setCourseNotice] = useState("");
  const [fallback, setFallback] = useState(false);
  const [zoom, setZoom] = useState(false);
  const [screenZoom, setScreenZoom] = useState(false);
  const history = useRef<{
    undo: { ui: ZnaUi; s: VnaState }[];
    redo: { ui: ZnaUi; s: VnaState }[];
  }>({ undo: [], redo: [] });
  const name = "QEL_ZNA_DEMO";
  const workspace = useRef<HTMLDivElement>(null);
  const root = useRef<HTMLDivElement>(null);
  const viewport = useRef<HTMLDivElement>(null);
  const editor = useRef<HTMLInputElement>(null);
  const s = props.state,
    zh = props.zh;
  const menuItems = znaMenuItems(ui, s);
  const softtool = znaSofttool(ui, s);
  const task = vnaLessons[course.lesson]!.tasks[course.task];
  const cue = courseCue(task, ui);
  const record = (id: string, afterUi = ui, state = s, beforeUi = ui) => {
    const accepted =
      task && acceptsCourseTask(task, { id, beforeUi, ui: afterUi, state });
    setCourseNotice(
      !accepted &&
        task?.field === beforeUi.field &&
        afterUi.info === "applied" &&
        ["↵", "GHz", "MHz", "kHz", "Hz", "x1"].includes(id)
        ? task.label[zh ? 0 : 1]
        : "",
    );
    if (!accepted) return;
    if (course.task + 1 < vnaLessons[course.lesson]!.tasks.length)
      setCourse({ ...course, task: course.task + 1 });
    else {
      setProgress((previous) => [
        ...previous,
        `${vnaProgressPrefix}-${course.lesson}`,
      ]);
      setCourse(
        course.lesson < vnaLessons.length - 1
          ? { lesson: course.lesson + 1, task: 0 }
          : { ...course, task: course.task + 1 },
      );
    }
  };
  const keys = useMemo<ZnaKey[]>(
    () => [
      ...znaKeys.filter((k) =>
        ui.menu
          ? ![
              "Go to Local",
              "remote-demo",
              "Clear Error",
              "User Menu",
              "Update Display",
              "On",
              "Once",
              "Off",
            ].includes(k.id)
          : true,
      ),
      ...traceHeaders(ui).map(({ trace, x, y, w, h }) => ({
        id: "trace-select-" + trace.id,
        label: trace.name,
        x: x + w / 2,
        y: y + h / 2,
        w,
        h,
      })),
      ...(znaSofttool(ui, s)
        ? softtoolKeys(znaSofttool(ui, s)!)
        : znaMenuItems(ui, s).map((item, i) => ({
            id: "soft:" + item.id,
            label: item.label,
            x: 728.5,
            y: 115.5 + i * 35,
            w: 149,
            h: 31,
          }))),
    ],
    [ui, s],
  );
  const exportCsv = () => {
    if (!s.capture) return false;
    const cfg = s.capture;
    const traces = ui.traces.filter((t) => t.visible);
    if (!traces.length) return false;
    const values = traces.map((t) =>
      traceData(t, s, ui.portDelays, ui.delayEnabled),
    );
    const rows = [
      "# QEL GENERATED DEMONSTRATION - NOT MEASURED DATA",
      `# power_dBm=${cfg.power},IF_BW_Hz=${cfg.bandwidth},averages=${cfg.averages}`,
      "frequency_Hz," +
        traces
          .flatMap((t) => [
            `${t.name}_${t.parameter}_magnitude_dB`,
            `${t.name}_phase_deg`,
            `${t.name}_unwrap_deg`,
            `${t.name}_real`,
            `${t.name}_imag`,
            `${t.name}_phase_delay_ns`,
            `${t.name}_group_delay_ns`,
          ])
          .join(","),
    ];
    for (let i = 0; i < cfg.points; i++) {
      const p = values[0]![i]!;
      rows.push(
        [
          p.f * 1e9,
          ...values.flatMap((v) => {
            const p = v[i]!;
            return [
              p.db,
              p.phase,
              p.unwrapped,
              p.re,
              p.im,
              p.phaseDelay,
              p.groupDelay,
            ];
          }),
        ].join(","),
      );
    }
    const url = URL.createObjectURL(
      new Blob([rows.join("\n")], { type: "text/csv;charset=utf-8" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download =
      (name.replace(/[^a-zA-Z0-9_-]/g, "_") || "QEL_ZNA_DEMO") +
      "_NOT_MEASURED.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    return true;
  };
  const press = (rawId: string) => {
    const key = rawId.replace(/^soft:/, "").replace(/~\d+-\d+$/, "");
    const id = ["Enter", "ENTER", "NumpadEnter"].includes(key) ? "↵" : key;
    if (ui.power && !ui.remote) {
      if (id === "tb-undo" || id === "tb-redo") {
        const from =
          id === "tb-undo" ? history.current.undo : history.current.redo;
        const to =
          id === "tb-undo" ? history.current.redo : history.current.undo;
        const snapshot = from.pop();
        if (snapshot) {
          to.push({ ui, s });
          props.dispatch({ type: "restore", state: snapshot.s });
          setUi({ ...snapshot.ui, info: id });
        } else setUi({ ...ui, info: "noHistory" });
        return;
      }
      if (id === "tb-maximize") {
        setScreenZoom(!screenZoom);
        return;
      }
      if (id === "tb-save") {
        const c = document.createElement("canvas");
        c.width = 1130;
        c.height = 1000;
        c.getContext("2d")!.drawImage(
          drawZna(s, ui),
          168,
          116,
          1130,
          1000,
          0,
          0,
          1130,
          1000,
        );
        const a = document.createElement("a");
        a.download = "QEL_ZNA_DEMONSTRATION_NOT_MEASURED.png";
        a.href = c.toDataURL();
        a.click();
        setUi({ ...ui, info: "diagramSaved" });
        return;
      }
      if (id === "tb-help" || id === "menu-Help") {
        window.open(
          "https://www.rohde-schwarz.com/us/manual/rs-zna-user-manual_78701-601863.html",
          "_blank",
          "noopener,noreferrer",
        );
        return;
      }
    }

    if (id === "Export demo CSV" && ui.power && !ui.remote) {
      const exported = exportCsv();
      setUi({
        ...ui,
        info: exported
          ? "exported"
          : s.capture
            ? "noVisibleTrace"
            : "acquireFirst",
      });
      return;
    }
    if (ui.power && !ui.remote && ["Save File", "Recall File"].includes(id)) {
      setFileTopic(id === "Save File" ? "save" : "recall");
      return;
    }
    // Read the visible editor at confirmation time, including same-value input.
    const beforeUi =
      ui.field &&
      ["↵", "GHz", "MHz", "kHz", "Hz", "x1"].includes(id) &&
      editor.current
        ? { ...ui, entry: editor.current.value }
        : ui;
    const result = operateZna(beforeUi, s, id);
    let nextState = s;
    for (const action of result.actions)
      nextState = vnaReducer(nextState, action);
    record(id, result.ui, nextState, beforeUi);
    if (
      result.actions.length ||
      result.ui.traces !== ui.traces ||
      result.ui.portDelays !== ui.portDelays ||
      result.ui.delayEnabled !== ui.delayEnabled ||
      [
        "Auto Scale",
        "Scale/Div 5 dB",
        "Scale/Div 10 dB",
        "Reference 0 dB",
        "Reference -10 dB",
        "Limit Check ON",
        "Limit Check OFF",
        "Limit -15 dB",
        "Limit -25 dB",
        "Data → Memory",
        "Clear Memory",
        "tb-zoom",
        "tb-reset-zoom",
        "tb-delete",
      ].includes(id)
    ) {
      history.current.undo.push({ ui, s });
      history.current.undo = history.current.undo.slice(-24);
      history.current.redo = [];
    }
    result.actions.forEach(props.dispatch);
    setUi(result.ui);
  };
  useEffect(() => {
    if (ui.field && editor.current) {
      editor.current.focus({ preventScroll: true });
      editor.current.select();
    }
  }, [ui.field]);
  useEffect(() => {
    const resize = new ResizeObserver(() => {
      if (!fallback) return;
      const img = root.current?.querySelector<HTMLImageElement>(
        ".zna-vector-fallback img",
      );
      if (img) img.src = drawZna(s, ui).toDataURL();
    });
    if (root.current) resize.observe(root.current);
    return () => resize.disconnect();
  }, [fallback, s, ui]);
  useGSAP(
    () => {
      const media = gsap.matchMedia();
      media.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.fromTo(
          ".zna-softtool__options",
          { opacity: 0, y: 5 },
          { opacity: 1, y: 0, duration: 0.2, ease: "power1.out" },
        );
      });
      return () => media.revert();
    },
    { scope: workspace, dependencies: [ui.menu], revertOnUpdate: true },
  );
  const info =
    explanations[ui.info] ??
    (ui.info === "exported"
      ? ["示範 CSV 已下載。", "Demonstration CSV downloaded."]
      : ui.info === "acquireFirst"
        ? [
            "先開 RF 並按 Single，再匯出示範資料。",
            "Enable RF and acquire Single before exporting.",
          ]
        : null);
  const screenImage = useMemo(() => {
    if (!screenZoom) return "";
    const c = document.createElement("canvas");
    c.width = 1130;
    c.height = 1000;
    c.getContext("2d")!.drawImage(
      drawZna(s, ui),
      168,
      116,
      1130,
      1000,
      0,
      0,
      1130,
      1000,
    );
    return c.toDataURL();
  }, [screenZoom, s, ui]);
  const activeTrace = activeZnaTrace(ui);
  const marker = s.capture
    ? markerSample(activeTrace, s, ui.portDelays, ui.delayEnabled)
    : null;
  const applyAction = (a: VnaAction) => {
    history.current.undo.push({ ui, s });
    history.current.redo = [];
    props.dispatch(a);
  };
  const applyField = (field: ZnaField, value: number) => {
    const result = operateZna({ ...ui, field, entry: String(value) }, s, "↵");
    history.current.undo.push({ ui, s });
    history.current.redo = [];
    result.actions.forEach(props.dispatch);
    setUi(result.ui);
    let state = s;
    for (const action of result.actions) state = vnaReducer(state, action);
    record("↵", result.ui, state, { ...ui, field, entry: String(value) });
  };
  return (
    <div
      className="zna-workspace"
      ref={workspace}
      data-power={ui.power ? "on" : "off"}
      data-remote={ui.remote ? "remote" : "local"}
      data-menu={ui.menu}
      data-active-trace={ui.activeTrace}
      data-trace-count={ui.traces.length}
      data-entry={ui.entry ?? ""}
      data-field={ui.field ?? ""}
      data-rf={s.rf ? "on" : "off"}
      data-sweep={s.continuous ? "continuous" : "hold"}
    >
      <ZnaCourseGuide
        lesson={course.lesson}
        task={course.task}
        completed={completed}
        zh={zh}
        onSelect={(lesson) => setCourse({ lesson, task: 0 })}
      />
      {task && (
        <div className="zna-next-action">
          <span>◉ {course.lesson + 1} / 11</span>
          <p>{task.label[zh ? 0 : 1]}</p>
        </div>
      )}
      <div className="zna-view-controls">
        <span>PHOTO REFERENCE / FOUR PORTS</span>
        <div>
          <button
            onClick={() => setScreenZoom(!screenZoom)}
            aria-pressed={screenZoom}
          >
            {zh ? "放大量測螢幕" : "Enlarge measurement screen"}
          </button>
          <button onClick={() => setZoom(!zoom)} aria-pressed={zoom}>
            {zh ? "放大操作面板" : "Enlarge controls"}
          </button>
          <button
            onClick={() => {
              props.dispatch({ type: "reset" });
              setUi({ ...initialZnaUi, power: true, info: "ready" });
            }}
          >
            {zh ? "重設示範" : "Reset demo"}
          </button>
          <a
            href="/instruments/vna.png"
            target="_blank"
            rel="noopener noreferrer"
          >
            {zh ? "實機照片" : "Reference photo"} ↗
          </a>
        </div>
      </div>
      <div className="zna-viewport" ref={viewport}>
        <div className="zna-viewer" ref={root}>
          {fallback ? (
            <div className="zna-vector-fallback">
              <img
                src={drawZna(s, ui).toDataURL()}
                alt={zh ? "ZNA 正面重建" : "Rebuilt ZNA front"}
              />
            </div>
          ) : (
            <SceneBoundary
              fallback={<div />}
              onFailure={() => setFallback(true)}
            >
              <Canvas
                orthographic
                frameloop="demand"
                dpr={[1, 1.75]}
                camera={{ position: [0, 0, 20], near: 0.1, far: 60, zoom: 75 }}
                gl={{ antialias: true, alpha: true }}
                onCreated={({ gl }) => {
                  gl.domElement.dataset.modelReuse = "ZNAFront";
                }}
                aria-label={
                  zh ? "ZNA 正面互動模型" : "ZNA interactive front model"
                }
              >
                <Scene
                  state={s}
                  ui={ui}
                  keys={keys}
                  front={props.front}
                  light={props.light}
                  onFailure={() => setFallback(true)}
                />
              </Canvas>
            </SceneBoundary>
          )}
          <div
            className={
              "zna-key-layer" + (fallback ? " zna-key-layer--fallback" : "")
            }
          >
            {keys.map((k) => (
              <button
                key={k.id + (k.slot ?? "")}
                className="zna-key"
                disabled={k.disabled}
                data-vna-cue={
                  cue === k.id.replace(/^soft:/, "").replace(/~\d+-\d+$/, "") ||
                  undefined
                }
                data-zna-key={k.id}
                aria-label={
                  k.id === "wheel"
                    ? zh
                      ? "調整輪：向上或向下滾動"
                      : "Wheel: scroll up or down"
                    : k.id.startsWith("soft:")
                      ? "Softtool " + k.label
                      : k.id
                }
                aria-pressed={
                  k.id.startsWith("trace-select-")
                    ? ui.activeTrace === Number(k.id.slice(13))
                    : ui.menu === k.id
                      ? true
                      : undefined
                }
                title={k.label.replaceAll("\n", " ")}
                style={
                  fallback
                    ? {
                        left: k.x / 12 + "%",
                        top: k.y / 7.7 + "%",
                        width: k.w / 12 + "%",
                        height: k.h / 7.7 + "%",
                      }
                    : undefined
                }
                onClick={() =>
                  k.id === "wheel" ? press("wheel-up") : press(k.id)
                }
                onWheel={
                  k.id === "wheel"
                    ? (e) => {
                        if (e.deltaY)
                          press(e.deltaY > 0 ? "wheel-down" : "wheel-up");
                      }
                    : undefined
                }
              />
            ))}
          </div>
        </div>
      </div>
      {screenZoom && (
        <section
          className="zna-screen-detail"
          aria-label={zh ? "放大量測螢幕" : "Enlarged measurement screen"}
        >
          <img
            src={screenImage}
            alt={
              zh
                ? "ZNA 示範畫面：工具列、曲線、格線與狀態資訊"
                : "ZNA demonstration: toolbar, trace, grid and status information"
            }
          />
          <div className="zna-screen-toolbar">
            {znaToolbar.map(([id, label]) => (
              <button key={id} onClick={() => press(id)}>
                {label}
              </button>
            ))}
          </div>
          <small>
            {zh
              ? "示範畫面 · 非實測資料；圖表縮放不更動掃頻設定。"
              : "Demonstration, not measured data; graph zoom does not change sweep settings."}
          </small>
        </section>
      )}
      {zoom && (
        <section
          className="zna-enlarged"
          aria-label={zh ? "放大觸控鍵盤" : "Enlarged touch controls"}
        >
          <div className="zna-enlarged__function">
            {["Trace", "Stimulus", "Channel", "System"].map((group, i) => (
              <div key={group}>
                <span>{group}</span>
                <div>
                  {(i === 0
                    ? [
                        "Meas",
                        "Format",
                        "Scale",
                        "Trace Config",
                        "Line",
                        "Marker",
                      ]
                    : i === 1
                      ? ["Start", "Stop", "Center", "Span"]
                      : i === 2
                        ? [
                            "Pwr Bw Avg",
                            "Sweep",
                            "Cal",
                            "Channel Config",
                            "Mode",
                            "Offset Embed",
                          ]
                        : [
                            "File Print",
                            "DUT",
                            "Applik",
                            "Display",
                            "Setup",
                            "Preset",
                          ]
                  ).map((id) => (
                    <button
                      key={id}
                      data-vna-cue={cue === id || undefined}
                      onClick={() => press(id)}
                      aria-pressed={ui.menu === id}
                    >
                      {id}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
          <div className="zna-enlarged__numbers">
            {[
              "7",
              "8",
              "9",
              "4",
              "5",
              "6",
              "1",
              "2",
              "3",
              "0",
              ".",
              "−",
              "ESC",
              "⌫",
              "↵",
            ].map((id) => (
              <button
                key={id}
                data-vna-cue={cue === id || undefined}
                onClick={() => press(id)}
                aria-label={"Key " + id}
              >
                {id}
              </button>
            ))}
          </div>
          <div className="zna-enlarged__adjust">
            {["Set to Marker", "Step Size", "up", "down", "Go to Local"].map(
              (id) => (
                <button key={id} onClick={() => press(id)}>
                  {id}
                </button>
              ),
            )}
          </div>
        </section>
      )}
      <section
        className="zna-softtool"
        aria-label={zh ? "對應設定視窗" : "Corresponding settings window"}
      >
        <div className="zna-softtool__heading">
          <div>
            <span className="studio-kicker">
              {ui.menu
                ? "SOFTTOOL / " + ui.menu.toUpperCase()
                : "APPLICATION WINDOW"}
            </span>
            <h3>
              {ui.power
                ? ui.menu ||
                  (zh
                    ? "選一個功能，展開它的畫面。"
                    : "Select a function to open its workspace.")
                : "STANDBY"}
            </h3>
          </div>
          <div className="zna-state-badges">
            <span>{ui.remote ? "REMOTE" : "LOCAL"}</span>
            <span className={s.rf ? "is-on" : ""}>
              RF {s.rf ? "ON" : "OFF"}
            </span>
            <span>{s.continuous ? "SWEEP ON" : "HOLD"}</span>
          </div>
        </div>
        <ZnaTraceControls ui={ui} zh={zh} onPress={press} cue={cue} />
        {ui.menu && (
          <p>
            {
              (descriptions[ui.menu] ?? [
                "按下方項目查看這個功能的對應畫面與說明。",
                "Select an item to view the corresponding function.",
              ])[zh ? 0 : 1]
            }
          </p>
        )}
        <div
          className="zna-function-strip"
          role="group"
          aria-label={zh ? "功能按鍵" : "Function keys"}
        >
          {[
            "Stimulus",
            "Scale",
            "Format",
            "Meas",
            "Cal",
            "Sweep",
            "Pwr Bw Avg",
            "Offset Embed",
            "File Print",
            "Trace Config",
          ].map((id) => (
            <button
              key={id}
              disabled={!ui.power || ui.remote}
              aria-pressed={ui.menu === id}
              data-vna-cue={
                cue === id ||
                (id === "Stimulus" &&
                  cue === "Start" &&
                  ui.menu !== "Stimulus") ||
                undefined
              }
              onClick={() => press(id)}
            >
              {id}
            </button>
          ))}
        </div>
        {softtool ? (
          <div className="zna-manual-workspace">
            <ZnaSofttoolPanel
              layout={softtool}
              locked={!ui.power || ui.remote}
              cue={cue}
              onPress={press}
            />
            <div className="zna-manual-workspace__context">
              <span className="studio-kicker">R&S ZNA / SOFTTOOL</span>
              <h4>{softtool.menu}</h4>
              <p>
                {zh
                  ? "依原廠手冊的軟鍵順序與側邊分頁重建。灰色項目為尚未模擬的硬體或選配功能。"
                  : "Rebuilt with the manual’s softkey order and side tabs. Gray items are hardware or options not modeled here."}
              </p>
              <a
                href={`https://scdn.rohde-schwarz.com/ur/pws/dl_downloads/pdm/cl_manuals/user_manual/1178_6462_01/ZNA_UserManual_en_41.pdf#page=${softtool.page}`}
                target="_blank"
                rel="noopener noreferrer"
              >
                {zh ? "對照原廠手冊" : "Compare with the manual"} · p.
                {softtool.page} ↗
              </a>
            </div>
          </div>
        ) : (
          ui.menu && (
            <div className="zna-softtool__options">
              {menuItems.map((item) => (
                <button
                  key={item.id}
                  data-zna-option={item.id}
                  onClick={() => press(item.id)}
                  aria-pressed={
                    item.id === s.parameter ||
                    (item.id === "Log Mag" && s.format === "log") ||
                    item.id.toLowerCase() === s.format
                  }
                  disabled={
                    ui.remote ||
                    !ui.power ||
                    (item.id === "Export demo CSV" &&
                      (!s.capture || !ui.traces.some((t) => t.visible)))
                  }
                >
                  {item.label}
                  {s.standards.includes(item.id) ? " ✓" : ""}
                </button>
              ))}
            </div>
          )
        )}
        {ui.field && (
          <form
            className="zna-numeric"
            onSubmit={(e) => {
              e.preventDefault();
              press("↵");
            }}
          >
            <label>
              <span>
                {ui.field.toUpperCase()} <small>{znaFieldUnit(ui.field)}</small>
              </span>
              <input
                data-vna-cue={cue === "↵" || undefined}
                ref={editor}
                aria-label={"ZNA " + ui.field}
                inputMode="decimal"
                enterKeyHint="done"
                value={ui.entry ?? String(znaFieldValue(s, ui, ui.field))}
                onChange={(e) => setUi({ ...ui, entry: e.target.value })}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.nativeEvent.isComposing) {
                    e.preventDefault();
                    e.stopPropagation();
                    if (!e.repeat) press("↵");
                  }
                  if (e.key === "Escape") {
                    e.preventDefault();
                    press("ESC");
                  }
                }}
                disabled={!ui.power || ui.remote}
              />
            </label>
            <button type="submit" data-vna-cue={cue === "↵" || undefined}>
              ENTER ↵
            </button>
            <button type="button" onClick={() => press("ESC")}>
              ESC
            </button>
            {frequencyFields.has(ui.field) && (
              <div className="zna-units">
                {["GHz", "MHz", "kHz", "Hz"].map((unit) => (
                  <button type="button" key={unit} onClick={() => press(unit)}>
                    {unit}
                  </button>
                ))}
              </div>
            )}
            <small>
              {ui.field === "points"
                ? "201 / 401 / 801 / 1601"
                : ui.field === "bandwidth"
                  ? "100 / 1000 / 10000 / 100000 Hz"
                  : ui.field === "averages"
                    ? "1 – 16"
                    : frequencyFields.has(ui.field)
                      ? zh
                        ? "本版示範窗口 4–8 GHz"
                        : "Demo window 4–8 GHz"
                      : ""}
            </small>
          </form>
        )}
        {courseNotice && (
          <p className="zna-course-notice" role="status">
            {zh
              ? "數值已套用。本步目標："
              : "Value applied. This step requires: "}
            {courseNotice}
          </p>
        )}
        {ui.menu === "File Print" && (
          <ZnaFileGuide
            zh={zh}
            topic={fileTopic}
            canContinue={task?.event === "file-read"}
            locked={!ui.power || ui.remote}
            onContinue={() => record("file-read")}
          />
        )}
        {ui.menu === "Channel Config" && (
          <div className="zna-channel-card">
            <strong>Channel 1</strong>
            <span>
              {s.start} – {s.stop} GHz
            </span>
            <span>
              Trc1 / {s.parameter} / {s.points} points
            </span>
            <span>
              {s.power} dBm / IF {s.bandwidth} Hz
            </span>
          </div>
        )}
        {ui.menu === "Cal" && (
          <a
            className="zna-cal-video"
            data-vna-cue={cue === "cal-video" || undefined}
            href={calibrationVideoPath}
            target="_blank"
            rel="noopener noreferrer"
            onClick={() => record("video")}
          >
            {zh ? "開啟 VNA 校正影片庫" : "Open VNA calibration videos"} ↗
          </a>
        )}
        {ui.menu === "Cal" && (
          <details className="zna-cal-practice">
            <summary>
              {zh
                ? "額外練習：原有虛擬校正流程"
                : "Optional: existing virtual calibration practice"}
            </summary>
            <ZnaCalibrationPanel
              state={s}
              locked={!ui.power || ui.remote}
              zh={zh}
              onAction={applyAction}
              onPress={press}
            />
          </details>
        )}
        {["Electrical Delay", "Offset Embed"].includes(ui.menu) && (
          <ZnaDelayPanel
            ui={ui}
            state={s}
            zh={zh}
            onPress={press}
            onField={applyField}
            cue={cue}
          />
        )}
        {ui.menu === "Marker" && (
          <div className="zna-marker-readout">
            M1 <b>{s.marker.toFixed(4)} GHz</b>
            <span>
              {marker
                ? `${traceValue(marker, activeTrace.format).toFixed(4)} ${traceFormats.find((f) => f.id === activeTrace.format)?.unit}`
                : "—"}
            </span>
          </div>
        )}
        {info && (
          <p className="zna-feedback" role="status">
            {ui.port ? `Port ${ui.port} · ` : ""}
            {info[zh ? 0 : 1]}
          </p>
        )}
        <div className="zna-acquisition">
          <span data-testid="zna-readout">
            {s.parameter} · {s.start.toFixed(4)}–{s.stop.toFixed(4)} GHz ·{" "}
            {s.power} dBm · {s.points} pts · IF {s.bandwidth} Hz
          </span>
          <span>
            {zh ? "示範取得次數" : "Demo acquisitions"} {s.count}
          </span>
        </div>
        <p className="zna-result-note" role="status">
          {messages[s.note]?.[zh ? "zh-TW" : "en"]}
        </p>
      </section>
    </div>
  );
}
