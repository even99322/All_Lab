import { quantumReducer, type QuantumAction, type QuantumState } from "./state";

type Pair = readonly [string, string];
export type QuantumTask = {
  label: Pair;
  target: string;
  tab?: string;
  event: QuantumAction["type"];
  key?: keyof QuantumState;
  value?: string | number | boolean;
};
type Course = { title: Pair; text: Pair; source: string; tasks: QuantumTask[] };
const manual = "https://docs.zhinst.com/shfqc_user_manual/";
const setting = (
  key: keyof QuantumState,
  value: string | number,
  tab: string,
  label: Pair,
): QuantumTask => ({ event: "setting", key, value, tab, target: key, label });
const action = (
  event: QuantumTask["event"],
  label: Pair,
  value?: boolean,
  tab?: string,
): QuantumTask => ({ event, target: event, label, value, tab });
export const quantumProgressPrefix = "quantum-time-v1";
export const quantumLessons: readonly Course[] = [
  {
    title: ["先認識 SG 與 QA", "Meet SG and QA"],
    text: [
      "SG 負責產生控制波形；QA 同時有讀出訊號生成與輸入分析。先啟動本機示範，再實際切換兩個工作區。這是 LabOne 流程練習，不會連上或操作實驗室儀器。",
      "SG generates control waveforms. QA provides readout generation and input analysis. Start the local demo and visit both workspaces. This practices LabOne concepts without connecting to laboratory hardware.",
    ],
    source: manual + "functional_overview.html",
    tasks: [
      action("session", ["按「啟動示範」。", "Press Start demo."], true),
      setting("channel", "qa", "", [
        "切換 QA，辨認讀出與輸入分析區。",
        "Select QA: readout and input analysis.",
      ]),
      setting("channel", "sg", "", [
        "切回 SG，準備產生控制波形。",
        "Return to SG to generate a waveform.",
      ]),
    ],
  },
  {
    title: ["中心頻率、偏移與 Range", "Center, offset and range"],
    text: [
      "Center 是 RF 中心，Digital Offset 是數位移頻；本練習顯示的載波為兩者相加。Range 是滿幅尺度，不代表脈衝的平均功率。以下數字只是練習目標，不是實際樣品的安全設定。數值輸入後按 ↵ 或鍵盤 Enter 確認。",
      "RF Center and Digital Offset combine to set this example's carrier. Range specifies full-scale output, not a pulse's mean power. These are exercise targets, not safe settings for a real sample. Confirm numeric entries with ↵ or keyboard Enter.",
    ],
    source: manual + "functional_description/in_out_tab.html",
    tasks: [
      setting("center", 6, "In/Out", [
        "輸入 Center Frequency 6 GHz，按 Enter。",
        "Confirm Center Frequency = 6 GHz with Enter.",
      ]),
      setting("offset", 0, "In/Out", [
        "輸入 Digital Offset 0 MHz，按 Enter。",
        "Confirm Digital Offset = 0 MHz with Enter.",
      ]),
      setting("range", -10, "In/Out", [
        "選 Output Range −10 dBm。",
        "Select Output Range = −10 dBm.",
      ]),
    ],
  },
  {
    title: ["波形、取樣率與脈衝長度", "Waveform, sampling and duration"],
    text: [
      "波形以正規化振幅表示。時長 T=N/fs：512 samples 配 1 GSa/s 就是 512 ns。改取樣率也會改整個波形的時間尺度。此處只畫基頻包絡，不是假裝畫出 GHz 載波或真實量測；樣本數以本練習的32至4096、16為倍數範圍操作。",
      "Amplitude is normalized. Duration T=N/fs: 512 samples at 1 GSa/s lasts 512 ns. Sampling rate changes the waveform's time scale. The plot is a baseband illustration, not a GHz carrier or a measurement. This exercise uses 32–4096 samples in multiples of 16.",
    ],
    source: manual + "tutorials/tutorial_awg.html",
    tasks: [
      setting("waveform", "gaussian", "AWG", [
        "選 gaussian 波形。",
        "Select the gaussian waveform.",
      ]),
      setting("amplitude", 0.4, "AWG", [
        "輸入 Amplitude 0.4，按 Enter。",
        "Confirm Amplitude = 0.4 with Enter.",
      ]),
      setting("samples", 512, "AWG", [
        "輸入512個樣本，按 Enter。",
        "Confirm 512 Waveform Samples with Enter.",
      ]),
      setting("rate", 1, "AWG", [
        "選1 GSa/s，觀察時長變成512 ns。",
        "Select 1 GSa/s and inspect the 512 ns duration.",
      ]),
    ],
  },
  {
    title: ["準備波形，再播放與停止", "Prepare, play and stop"],
    text: [
      "實機 To Device 會編譯並傳入序列及波形；本頁只準備預設的本機示範。先準備波形，再開 Output 與 Run。Stop 停止序列，但不等於 Output OFF。修改波形後需要重新準備。",
      "On hardware, To Device compiles and uploads sequence and waveform data. Here it only prepares a local preset. Prepare, enable Output, then Run. Stop halts playback but does not disable Output. Waveform changes require preparation again.",
    ],
    source: manual + "functional_description/awg.html",
    tasks: [
      action("upload", [
        "按 To Device，確認示範已準備。",
        "Press To Device and confirm Demo prepared.",
      ]),
      action("output", ["按 Output，切成 ON。", "Switch Output ON."], true),
      action("run", ["按 Run，確認 PLAYING。", "Press Run and check PLAYING."]),
      action("stop", [
        "按 Stop，觀察 Output 仍是 ON。",
        "Press Stop; Output remains ON.",
      ]),
    ],
  },
  {
    title: ["External Trigger 與 Waiting", "External trigger and Waiting"],
    text: [
      "External 模式把序列等待事件的概念獨立出來：Run 後先 Waiting，事件到來才播放。本頁按鈕只送本機示範事件，不是實體 TTL，也沒有替你驗證觸發接線與邊緣。",
      "External mode waits for an event: Run enters Waiting, then a trigger starts playback. The demo trigger is a local event, not physical TTL. Real source, edge and wiring still require verification.",
    ],
    source: manual + "tutorials/tutorial_synchronization.html",
    tasks: [
      setting("trigger", "external", "Trigger", [
        "選 Trigger Source external。",
        "Select external Trigger Source.",
      ]),
      action("upload", [
        "按 To Device，重新準備序列。",
        "Prepare again with To Device.",
      ]),
      action("output", ["將 Output 切成 ON。", "Switch Output ON."], true),
      action("run", [
        "按 Run，觀察 WAITING。",
        "Press Run and inspect WAITING.",
      ]),
      action(
        "trigger",
        [
          "按「送出示範觸發」，觀察 PLAYING。",
          "Send demo trigger and inspect PLAYING.",
        ],
        undefined,
        "Trigger",
      ),
      action("stop", ["按 Stop。", "Press Stop."]),
      action(
        "output",
        ["另按 Output，切成 OFF。", "Separately switch Output OFF."],
        false,
      ),
    ],
  },
  {
    title: ["QA Readout 與積分視窗", "QA readout and integration"],
    text: [
      "Spectroscopy 與 Readout 不是同一種分析。在時域脈衝練習中選 Readout；積分視窗決定分析輸入的時間區間，不是輸出脈衝長度。實機還需要適當的積分權重與延遲；本頁不產生真實權重或宣稱量子態判讀。",
      "Spectroscopy and Readout are different analysis modes. Use Readout for this pulse exercise. The integration window sets the input-analysis interval, not the output pulse duration. Hardware also needs appropriate weights and delay; this page supplies no measured weights or state discrimination.",
    ],
    source: manual + "functional_description/qa_setup_tab.html",
    tasks: [
      setting("mode", "readout", "QA Setup", [
        "選 Application Mode readout。",
        "Select readout Application Mode.",
      ]),
      setting("integration", 512, "QA Setup", [
        "設定 Integration Window 512 ns，按 Enter。",
        "Confirm a 512 ns Integration Window with Enter.",
      ]),
      setting("inputRange", -15, "In/Out", [
        "選 Input Range −15 dBm；不把它當成實際輸入功率。",
        "Select Input Range −15 dBm; this is not measured input power.",
      ]),
    ],
  },
  {
    title: ["準備讀出與取得示範結果", "Prepare readout and acquire"],
    text: [
      "讀出需要準備波形、Input 與 Output。Acquire 啟動本機結果示範；取得中設定暫時鎖住。I、Q 是複數訊號的兩個分量，畫面的點僅示意結果形式，不能當成真實樣品、雜訊或量子態資料。",
      "Readout needs a prepared waveform, Input and Output. Acquire starts the local result example and temporarily locks settings. I and Q are components of a complex signal. The displayed points illustrate presentation, not a sample, noise measurement or quantum state.",
    ],
    source: manual + "functional_description/qa_result_tab.html",
    tasks: [
      action("upload", [
        "按 To Device，準備本機讀出脈衝。",
        "Prepare the local readout pulse with To Device.",
      ]),
      action("input", ["將 Input 切成 ON。", "Switch Input ON."], true),
      action("output", ["將 Output 切成 ON。", "Switch Output ON."], true),
      action(
        "acquire",
        ["開啟 QA Result，按 Acquire。", "Open QA Result and press Acquire."],
        undefined,
        "QA Result",
      ),
    ],
  },
  {
    title: ["結果筆數與平均", "Result length and averaging"],
    text: [
      "Result Length 是結果位置的數目；Averages 是每個位置累積的次數。Cyclic 先輪過各位置再重複，Sequential 先完成同一位置的平均再往下。平均通常以較長量測時間交換較小的隨機誤差，但不能消除系統誤差；此處不偽造平均後的真實雜訊改善。",
      "Result Length counts result positions; Averages counts repetitions per position. Cyclic revisits positions in rounds; Sequential finishes each position's repetitions first. Averaging trades acquisition time for reduced random error, not systematic-error removal. This demo does not fabricate a measured noise improvement.",
    ],
    source: manual + "functional_description/qa_result_tab.html",
    tasks: [
      setting("length", 16, "QA Result", [
        "確認 Result Length 16，按 Enter。",
        "Confirm Result Length = 16 with Enter.",
      ]),
      setting("averages", 32, "QA Result", [
        "設定 Averages 32，按 Enter。",
        "Confirm Averages = 32 with Enter.",
      ]),
      setting("averaging", "sequential", "QA Result", [
        "選 sequential，對照上方說明。",
        "Select sequential and compare the explanation.",
      ]),
      action("upload", [
        "按 To Device，準備目前示範設定。",
        "Prepare the current example with To Device.",
      ]),
      action(
        "acquire",
        [
          "按 Acquire，觀察取得中與完成的狀態。",
          "Press Acquire and observe acquisition and completion.",
        ],
        undefined,
        "QA Result",
      ),
    ],
  },
  {
    title: ["停止與關閉輸入／輸出", "Stop and disable I/O"],
    text: [
      "最後分別確認序列停止、Output OFF 與 Input OFF；停止播放和關閉類比輸出是不同操作。實機收尾仍須依接線、負載及現場流程。本課只記錄本機練習，不代表實機資格認證。",
      "Finish by separately checking stopped playback, Output OFF and Input OFF. Stopping playback and disabling analog output are distinct. Follow local hardware and load procedures on the real bench. This records local practice, not hardware certification.",
    ],
    source: manual + "functional_description/in_out_tab.html",
    tasks: [
      action("stop", [
        "按 Stop，先停止或取消取得。",
        "Press Stop to halt or cancel acquisition.",
      ]),
      action("output", ["將 Output 切成 OFF。", "Switch Output OFF."], false),
      action("input", ["將 Input 切成 OFF。", "Switch Input OFF."], false),
    ],
  },
];

/** Exercise setup, only on explicit lesson selection; never counted as practice. */
export function quantumLessonStart(lesson: number): QuantumAction[] {
  const actions: QuantumAction[] = [{ type: "reset" }];
  if (lesson > 0) actions.push({ type: "session" });
  if (lesson >= 5) {
    actions.push({ type: "setting", key: "channel", value: "qa" });
    if (lesson >= 6)
      actions.push({ type: "setting", key: "mode", value: "readout" });
    if (lesson >= 7) actions.push({ type: "input" }, { type: "output" });
  }
  return actions;
}

export function quantumTaskPassed(
  task: QuantumTask,
  before: QuantumState,
  event: QuantumAction,
  after: QuantumState,
): boolean {
  if (event.type !== task.event) return false;
  if (event.type === "setting")
    return (
      event.key === task.key &&
      ["quantumSetting", "channelSet"].includes(after.note) &&
      after[task.key!] === task.value
    );
  if (event.type === "session") return after.session && !before.session;
  if (event.type === "output")
    return after.output === task.value && before.output !== after.output;
  if (event.type === "input")
    return after.input === task.value && before.input !== after.input;
  if (event.type === "upload")
    return after.uploaded && after.note === "uploaded";
  if (event.type === "run") return after.running || after.waiting;
  if (event.type === "trigger")
    return before.waiting && after.running && !after.waiting;
  if (event.type === "stop") return after.note === "quantumStopped";
  if (event.type === "acquire") return !before.acquiring && after.acquiring;
  return false;
}

export function simulateQuantumLesson(lesson: number, initial: QuantumState) {
  return quantumLessonStart(lesson).reduce(quantumReducer, initial);
}
