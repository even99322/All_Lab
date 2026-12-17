import { routePaths } from "../../routes/routeDefinitions";
import type { ZnaUi } from "./znaControls";
import type { VnaState } from "./state";
export const znaGettingStarted =
  "https://scdn.rohde-schwarz.com/ur/pws/dl_downloads/pdm/cl_manuals/getting_started/1178_6456_01/ZNA_GettingStarted_en_27.pdf";
export const znaUserManual =
  "https://scdn.rohde-schwarz.com/ur/pws/dl_downloads/pdm/cl_manuals/user_manual/1178_6462_01/ZNA_UserManual_en_41.pdf";
export const calibrationVideoPath = `${routePaths.workspaceVideos}?category=equipment&topic=vna`;
type Words = [string, string];
export type CourseTask = {
  event: string;
  label: Words;
  menu?: string;
  tab?: string;
  field?: string;
  key?: string;
};
export type VnaLesson = {
  title: Words;
  text: Words;
  page: number;
  tasks: CourseTask[];
};
const press = (
  key: string,
  label: Words,
  menu?: string,
  tab?: string,
): CourseTask => ({ event: `press:${key}`, key, label, menu, tab });
const edit = (
  field: string,
  key: string,
  label: Words,
  menu: string,
  tab?: string,
): CourseTask => ({ event: `edit:${field}`, key, field, label, menu, tab });
export const vnaLessons: VnaLesson[] = [
  {
    title: ["Stimulus · 兩種掃頻設定", "Stimulus · two frequency views"],
    page: 637,
    text: [
      "Start／Stop 是頻段兩端；Center=(Start+Stop)/2，Span=Stop−Start。兩種方式設定同一個掃頻窗口，不是兩個獨立掃描。選欄位、輸入數字，再按 ENTER。本教學窗口為 4–8 GHz。",
      "Start/Stop are sweep endpoints. Center=(Start+Stop)/2 and Span=Stop−Start describe the same window. Select a field, enter a value and press ENTER. This trainer uses a 4–8 GHz window.",
    ],
    tasks: [
      edit(
        "start",
        "Start",
        [
          "設定 Start Frequency，例如 5 GHz。",
          "Set Start Frequency, for example 5 GHz.",
        ],
        "Stimulus",
      ),
      edit(
        "stop",
        "Stop",
        [
          "設定 Stop Frequency，例如 7 GHz。",
          "Set Stop Frequency, for example 7 GHz.",
        ],
        "Stimulus",
      ),
      edit(
        "center",
        "Center",
        [
          "改用 Center Frequency，例如 6.1 GHz，觀察 Start／Stop 同時改變。",
          "Set Center Frequency, e.g. 6.1 GHz, and watch both endpoints change.",
        ],
        "Stimulus",
      ),
      edit(
        "span",
        "Span",
        [
          "設定 Span Frequency，例如 0.6 GHz，觀察兩端對稱移動。",
          "Set Span Frequency, e.g. 0.6 GHz, and watch the endpoints move symmetrically.",
        ],
        "Stimulus",
      ),
    ],
  },
  {
    title: ["Scale · Auto Scale", "Scale · Auto Scale"],
    page: 548,
    text: [
      "Auto Scale Trace 只調整目前 Trace 的顯示範圍，不更改頻段、功率或原始複數資料；其他格式可分別設定比例。",
      "Auto Scale Trace changes the active trace’s display scale without changing the frequency window, power or complex data. Each format keeps its own scale.",
    ],
    tasks: [
      press(
        "Auto Scale",
        ["按 Scale → Auto Scale Trace。", "Press Scale → Auto Scale Trace."],
        "Scale",
      ),
    ],
  },
  {
    title: ["Format · 讀懂複數訊號", "Format · read a complex signal"],
    page: 542,
    text: [
      "同一組複數 S 參數可以用不同方式顯示。逐一按過七種格式，觀察座標與單位改變；Real 與 Imag 都是帶正負號的線性值。",
      "The same complex S-parameter can be displayed in different formats. Try all seven and compare axes and units; Real and Imag are signed linear values.",
    ],
    tasks: [
      press(
        "dB Mag",
        [
          "dB Mag：20 log₁₀|S|；振幅比 0.1 對應 −20 dB。",
          "dB Mag: 20 log₁₀|S|; amplitude ratio 0.1 is −20 dB.",
        ],
        "Format",
      ),
      press(
        "Phase",
        [
          "Phase：arg(S)，以度顯示並包回 −180°～180°；跳變不一定是訊號不連續。",
          "Phase: arg(S) in degrees, wrapped to −180°…180°. A wrap is not necessarily a physical discontinuity.",
        ],
        "Format",
      ),
      press(
        "Unwrap Phase",
        [
          "Unwrap Phase：移除 360° 的包裹跳變；需有足夠密的頻率取樣，零振幅附近相位可能不穩。",
          "Unwrap Phase removes 360° wraps. Sampling must be dense enough; phase can be unstable near zero magnitude.",
        ],
        "Format",
      ),
      press(
        "Polar",
        [
          "Polar：複數平面以 Re(S)、Im(S) 為座標；中心是 (0,0)，距離為 |S|，角度為相位。",
          "Polar: Re(S) and Im(S) coordinates. The center is (0,0); radius is |S| and angle is phase.",
        ],
        "Format",
      ),
      press(
        "Smith",
        [
          "Smith：反射係數 Γ 的阻抗網格，z=(1+Γ)/(1−Γ)。匹配判讀應選 S11 或 S22；S21 畫在此網格上不能解釋成輸入阻抗。",
          "Smith: an impedance grid for reflection coefficient Γ, z=(1+Γ)/(1−Γ). Use S11/S22 for matching; S21 on this grid is not input impedance.",
        ],
        "Format",
      ),
      press(
        "Imag",
        [
          "Imag（你說的 img）：Im(S)，複數 S 參數的虛部，線性、無單位。",
          "Imag: Im(S), the signed imaginary part of the complex S-parameter; linear and dimensionless.",
        ],
        "Format",
      ),
      press(
        "Real",
        [
          "Real：Re(S)，複數 S 參數的實部，線性、無單位。",
          "Real: Re(S), the signed real part of the complex S-parameter; linear and dimensionless.",
        ],
        "Format",
      ),
    ],
  },
  {
    title: ["Meas · S 參數與方向", "Meas · S-parameters and direction"],
    page: 366,
    text: [
      "Sij 的第二個索引 j 是激發埠、第一個索引 i 是接收埠。S11／S22 為反射；S21／S12 為傳輸。切換只更改目前選取的 Trace。",
      "In Sij, j is the driven port and i is the receiving port. S11/S22 are reflection; S21/S12 are transmission. Only the selected trace changes.",
    ],
    tasks: [
      press(
        "S11",
        [
          "選 S11：Port 1 激發、Port 1 接收。",
          "Select S11: drive port 1, receive at port 1.",
        ],
        "Meas",
      ),
      press(
        "S21",
        ["選 S21：Port 1 → Port 2。", "Select S21: port 1 → port 2."],
        "Meas",
      ),
      press(
        "S12",
        ["選 S12：Port 2 → Port 1。", "Select S12: port 2 → port 1."],
        "Meas",
      ),
      press(
        "S22",
        [
          "選 S22：Port 2 激發、Port 2 接收。",
          "Select S22: drive port 2, receive at port 2.",
        ],
        "Meas",
      ),
    ],
  },
  {
    title: ["Cal · 校正影片", "Cal · calibration video"],
    page: 689,
    text: [
      "校正操作請參考你提供的 VNA 校正影片。以下入口直接開啟影片庫的 VNA 主題；本教學只記錄開啟入口，不宣稱已看完或完成實機校正。原有虛擬校正頁仍可自由練習。",
      "Use the supplied VNA calibration video. The link opens the VNA topic in the video library. This lesson records opening the link, not watching completion or hardware calibration. The existing virtual calibration panel remains available.",
    ],
    tasks: [
      press(
        "Cal",
        ["按 Cal，查看對應的校正頁。", "Press Cal to inspect its softtool."],
        "Cal",
      ),
      {
        event: "video",
        key: "cal-video",
        label: [
          "開啟 VNA 校正影片庫。",
          "Open the VNA calibration video library.",
        ],
        menu: "Cal",
      },
    ],
  },
  {
    title: ["Sweep · 取樣點數", "Sweep · sampling points"],
    page: 655,
    text: [
      "線性掃頻的頻率間隔 Δf=(Stop−Start)/(Points−1)。增加點數可更細緻地取樣窄線形，但通常需要較長掃描時間；點數不是 IF 頻寬，也不等同真實解析度。",
      "For a linear sweep, Δf=(Stop−Start)/(Points−1). More points sample narrow features more densely, usually taking longer. Point count is not IF bandwidth or complete physical resolution.",
    ],
    tasks: [
      edit(
        "points",
        "Points",
        [
          "輸入 401、801 或 1601 點，觀察 Freq Step Size。",
          "Enter 401, 801 or 1601 points and inspect Freq Step Size.",
        ],
        "Sweep",
        "Sweep Params",
      ),
    ],
  },
  {
    title: ["Pwr Bw Avg · 功率與平均", "Pwr Bw Avg · power and averaging"],
    page: 653,
    text: [
      "功率使用 dBm（相對 1 mW），不是 dB 的相對比值。−10 dBm=0.1 mW、−20 dBm=0.01 mW。Average Factor 是掃描平均的次數；ON 啟用、OFF 保留數字但停用。此模型僅示意雜訊降低趨勢，並非實機平均累積器或待測物安全額定值。",
      "Power is in dBm referenced to 1 mW, not a relative dB ratio. −10 dBm=0.1 mW and −20 dBm=0.01 mW. Average Factor sets averaging count; OFF retains the factor while disabling averaging. Noise reduction is illustrative, not a hardware accumulator or a DUT safety rating.",
    ],
    tasks: [
      edit(
        "power",
        "Source Power",
        ["將 Power 設為 −10 dBm。", "Set Power to −10 dBm."],
        "Pwr Bw Avg",
        "Source Power",
      ),
      edit(
        "averages",
        "Averages",
        [
          "切到 Average，將 Factor 設為 4。",
          "Open Average and set Factor to 4.",
        ],
        "Pwr Bw Avg",
        "Average",
      ),
      {
        ...press(
          "Average Toggle",
          [
            "關閉 Average，確認 Factor 仍為 4。",
            "Turn Average OFF; Factor remains 4.",
          ],
          "Pwr Bw Avg",
          "Average",
        ),
        event: "average-off",
      },
      {
        ...press(
          "Average Toggle",
          ["再次開啟 Average。", "Turn Average ON again."],
          "Pwr Bw Avg",
          "Average",
        ),
        event: "average-on",
      },
    ],
  },
  {
    title: ["Offset · Electrical Delay", "Offset · Electrical Delay"],
    page: 875,
    text: [
      "先在電磁鐵 DC 未通電的背景條件下，讓 VNA RF 維持可掃描，選定實驗量測頻段，再調整 Electrical Delay 以補償纜線造成的相位斜率，讓背景相位在該頻段較平順；不是用濾波把共振特徵抹平。這裡教的是電氣延遲補償，並非 Phase Delay 曲線。每埠填單程延遲，反射路徑會經過兩次。本頁不連接實機，也無法驗證真實 DC 狀態。",
      "Use a background measurement with electromagnet DC OFF and VNA RF available for sweeping. Choose the measurement band, then adjust Electrical Delay to compensate cable phase slope and smooth the background across that band. Do not filter away resonance features. This is electrical-delay compensation, not a Phase Delay plot. Enter one-way port delay; reflection traverses it twice. This page cannot verify real DC state or control hardware.",
    ],
    tasks: [
      press(
        "S21",
        [
          "先選 S21，使用 Port 1／2 的傳輸路徑。",
          "Select S21 to use the transmission path through ports 1 and 2.",
        ],
        "Meas",
      ),
      press(
        "Unwrap Phase",
        [
          "先切換 Unwrap Phase，觀察背景相位斜率。",
          "Select Unwrap Phase to inspect the background phase slope.",
        ],
        "Format",
      ),
      edit(
        "delay",
        "Port Delay",
        [
          "按 Offset Embed → Delay，選 Port 1／2，輸入非零的延遲（ns），比較補償前後。",
          "Press Offset Embed → Delay, choose port 1/2, enter a nonzero delay in ns and compare the phase.",
        ],
        "Offset Embed",
      ),
    ],
  },
  {
    title: ["File · 儲存與載入說明", "File · saving and recalling setups"],
    page: 917,
    text: [
      "實機的 File／Save 可儲存量測設定，包括校正資料、Electrical Delay 補償、Phase Delay 顯示格式、掃頻條件與 Trace 等；Open／Recall 則載入先前儲存的設定。校正資料是否包含在檔案內，依實機儲存選項而定。這一項只需閱讀說明，不需要選擇或下載電腦檔案。",
      "On the instrument, File/Save stores measurement setups such as calibration data, electrical-delay compensation, phase-delay display, sweep settings and traces. Open/Recall loads a saved setup. Inclusion of calibration data depends on the instrument’s save options. This lesson is explanatory; no computer file needs to be selected or downloaded.",
    ],
    tasks: [
      press(
        "File Print",
        [
          "按 File Print，閱讀儲存與載入設定的說明。",
          "Press File Print to read about saving and recalling instrument setups.",
        ],
        "File Print",
      ),
      {
        event: "file-read",
        key: "File Guide Confirm",
        menu: "File Print",
        label: [
          "閱讀 Save／Recall 的用途，按「我了解，繼續教學」。",
          "Read the Save/Recall descriptions, then select ‘Understood, continue’.",
        ],
      },
    ],
  },
  {
    title: ["RF · 射頻與掃描分開", "RF · separate RF and acquisition"],
    page: 683,
    text: [
      "RF ON／OFF 控制示範激發；Continuous／Single／Hold 控制資料取得。Hold 停止更新但保留 RF，因此不能用停止掃描代替關閉 RF。",
      "RF ON/OFF controls the demonstration source; Continuous/Single/Hold control acquisition. Hold stops updates but leaves RF on, so stopping a sweep is not RF OFF.",
    ],
    tasks: [
      {
        ...press(
          "Enable RF (demo)",
          ["開啟 RF All Channels。", "Turn RF All Channels ON."],
          "Pwr Bw Avg",
          "Source Power",
        ),
        event: "rf-on",
      },
      press(
        "Continuous",
        [
          "按 Sweep → Sweep Control → Continuous。",
          "Press Sweep → Sweep Control → Continuous.",
        ],
        "Sweep",
        "Sweep Control",
      ),
      press(
        "Hold",
        [
          "按 Stop Sweep，確認 RF 仍為 ON。",
          "Press Stop Sweep and confirm RF remains ON.",
        ],
        "Sweep",
        "Sweep Control",
      ),
      {
        ...press(
          "RF Off All Channels",
          [
            "回到 Source Power，關閉 RF。",
            "Return to Source Power and turn RF OFF.",
          ],
          "Pwr Bw Avg",
          "Source Power",
        ),
        event: "rf-off",
      },
    ],
  },
  {
    title: ["Trace · 新增與疊圖", "Trace · add and overlay"],
    page: 565,
    text: [
      "一個通道可有多條 Trace，分別指定 S 參數與格式並疊圖。新增後會選取新 Trace；最多八條。刪除只影響所選 Trace，至少保留一條。Polar 的中心固定為 (0,0)，兩軸同尺度。",
      "One channel can contain multiple traces with independent S-parameters and formats. A new trace becomes selected; this trainer allows eight. Delete affects the selected trace and keeps at least one. Polar stays centered at (0,0) with equal axis scaling.",
    ],
    tasks: [
      press(
        "Add Trace",
        ["按 Add Trace 新增曲線。", "Press Add Trace to add a curve."],
        "Trace Config",
      ),
      press(
        "S21",
        ["為新 Trace 選 S21。", "Select S21 for the new trace."],
        "Meas",
      ),
      press(
        "dB Mag",
        [
          "將新 Trace 設為 dB Mag，與其他 Trace 比較。",
          "Set the new trace to dB Mag and compare it with the others.",
        ],
        "Format",
      ),
      press(
        "Delete Trace",
        [
          "刪除目前選取的新 Trace，觀察其他曲線保留。",
          "Delete the selected new trace and observe the others remain.",
        ],
        "Trace Config",
      ),
    ],
  },
];
export type VnaCourseEvent = {
  id: string;
  beforeUi: ZnaUi;
  ui: ZnaUi;
  state: VnaState;
};
export function acceptsCourseTask(
  task: CourseTask,
  event: VnaCourseEvent,
): boolean {
  const { id, beforeUi, ui, state } = event;
  if (
    !beforeUi.power ||
    beforeUi.remote ||
    [
      "invalid",
      "delayBounds",
      "remoteLocked",
      "traceCap",
      "lastTrace",
      "rfFirst",
    ].includes(ui.info)
  )
    return false;
  if (task.event === "file-read")
    return id === "file-read" && ui.menu === "File Print";
  if (task.event === "video") return id === "video";
  if (task.event.startsWith("edit:")) {
    if (
      beforeUi.field !== task.field ||
      !["↵", "GHz", "MHz", "kHz", "Hz", "x1"].includes(id) ||
      ui.info !== "applied"
    )
      return false;
    if (task.field === "power") return state.power === -10;
    if (task.field === "averages") return state.averages === 4;
    if (task.field === "points") return state.points > 201;
    if (task.field === "delay")
      return (
        ui.delayEnabled &&
        [1, 2].includes(ui.delayPort) &&
        (ui.portDelays[ui.delayPort] ?? 0) !== 0
      );
    return true;
  }
  if (task.event === "average-off" || task.event === "average-on")
    return (
      id === "Average Toggle" &&
      state.averageEnabled === (task.event === "average-on")
    );
  if (task.event === "rf-on" || task.event === "rf-off")
    return (
      ["Enable RF (demo)", "RF Off All Channels"].includes(id) &&
      state.rf === (task.event === "rf-on")
    );
  if (task.event === "press:Continuous")
    return id === "Continuous" && state.continuous;
  if (task.event === "press:Hold")
    return id === "Hold" && !state.continuous && state.rf;
  if (task.event === "press:Add Trace")
    return (
      ["Add Trace", "tb-trace"].includes(id) &&
      ui.traces.length > beforeUi.traces.length
    );
  if (task.event === "press:Delete Trace")
    return (
      ["Delete Trace", "tb-delete"].includes(id) &&
      ui.traces.length < beforeUi.traces.length
    );
  return task.event === `press:${id}`;
}
export function courseCue(
  task: CourseTask | undefined,
  ui: ZnaUi,
): string | null {
  if (!task) return null;
  if (!ui.power) return "power";
  if (ui.remote) return "Go to Local";
  const currentMenu = ui.menu === "Electrical Delay" ? "Offset Embed" : ui.menu;
  if (task.menu && task.menu !== currentMenu)
    return task.menu === "Stimulus" ? "Start" : task.menu;
  if (
    task.tab &&
    (ui.softTabs[currentMenu] ??
      (
        {
          "Pwr Bw Avg": "Source Power",
          Sweep: "Sweep Params",
          "File Print": "Recall Sets",
        } as Record<string, string>
      )[currentMenu]) !== task.tab
  )
    return `tab:${currentMenu}:${task.tab}`;
  if (task.field === "delay" && !ui.delayEnabled) return "Compensation ON";
  if (task.field === "delay" && ![1, 2].includes(ui.delayPort))
    return "Next Delay Port";
  if (task.field) return ui.field === task.field ? "↵" : task.key!;
  return task.key ?? null;
}
