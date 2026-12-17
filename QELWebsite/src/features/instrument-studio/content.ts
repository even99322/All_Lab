import { vnaLessons, znaGettingStarted, znaUserManual } from "./vnaCourse";
import type { Instrument } from "./state";
export type Lang = "zh-TW" | "en";
export type Text = { "zh-TW": string; en: string };
export const tx = (zh: string, en: string): Text => ({ "zh-TW": zh, en });
export type Lesson = {
  title: Text;
  text: Text;
  action: Text;
  source: string;
  section: string;
};
const gs = "https://cdn.tmi.yokogawa.com/1/6218/files/IMGS210-01EN.pdf";
const zi = "https://docs.zhinst.com/shfqc_user_manual/";
export const instruments: Record<
  Instrument,
  {
    name: Text;
    model: string;
    brand: string;
    category: Text;
    intro: Text;
    tag: string;
    manual: string;
  }
> = {
  dc: {
    name: tx("DC 電壓／電流源", "DC voltage / current source"),
    model: "GS200",
    brand: "YOKOGAWA",
    category: tx("偏壓與磁場", "Bias & magnetic field"),
    intro: tx(
      "先建立正確的開關順序，再學會每個位數、量程與保護限制。",
      "Learn the output sequence, digit controls, ranges and compliance limits.",
    ),
    tag: "01",
    manual: gs,
  },
  vna: {
    name: tx("向量網路分析儀", "Vector network analyzer"),
    model: "ZNA",
    brand: "ROHDE & SCHWARZ",
    category: tx("微波響應", "Microwave response"),
    intro: tx(
      "從掃頻到 S 參數、標記與校正，建立第一條可以讀懂的示範曲線。",
      "Build and interpret a demonstration sweep with S-parameters, markers and calibration.",
    ),
    tag: "02",
    manual: znaGettingStarted,
  },
  quantum: {
    name: tx("量子控制器", "Qubit controller"),
    model: "SHFQC",
    brand: "ZURICH INSTRUMENTS",
    category: tx("訊號生成與讀出", "Generation & readout"),
    intro: tx(
      "用 LabOne 操作邏輯，走過波形、觸發與量子分析器的讀出流程。",
      "Explore waveforms, triggering and analyzer results through LabOne workflows.",
    ),
    tag: "03",
    manual: zi + "functional_overview.html",
  },
};
export const lessons: Record<Instrument, Lesson[]> = {
  dc: [
    {
      title: tx("先開 POWER", "Start with POWER"),
      text: tx(
        "從關機開始。按左下方 POWER 開機，確認來源為 0 mA、OUTPUT OFF。此流程練習以電流源驅動感性負載；本實驗室上限為 200 mA / 30 V。",
        "Begin powered off. Press the lower-left POWER key, then confirm 0 mA and OUTPUT OFF. This exercise uses current sourcing with lab ceilings of 200 mA / 30 V.",
      ),
      action: tx(
        "跟著 Pulse Ring 按 POWER。完成後會自動進入下一步；若 REMOTE 亮，先依下方面板說明按 ESC（LOCAL）。",
        "Follow the Pulse Ring to POWER. The next step opens automatically.",
      ),
      source: gs + "#page=63",
      section: "§3.4 · lab protocol",
    },
    {
      title: tx("設定電壓 LIMIT：30 V", "Set voltage compliance: 30 V"),
      text: tx(
        "在電流模式，30 V 是電壓保護 LIMIT；實際電壓會依負載改變。按 LIMIT、NUM LOCK，再逐鍵輸入 3、0，以 ENTER 確認。這個單一絕對值代表 ±30 V 的對稱限制。",
        "In current mode, 30 V is voltage compliance; actual voltage depends on the load. Press LIMIT, NUM LOCK, then the individual 3 and 0 keys. Confirm with ENTER. One magnitude defines symmetric ±30 V compliance.",
      ),
      action: tx(
        "LIMIT → NUM LOCK → 上排 3 → 下排 0 → ENTER。",
        "LIMIT → NUM LOCK → upper 3 → lower 0 → ENTER.",
      ),
      source: gs + "#page=83",
      section: "§4.1 / §5.4",
    },
    {
      title: tx("選擇電流檔：最高 200 mA", "Choose the 200 mA current range"),
      text: tx(
        "OUTPUT 維持 OFF。由 1 mA 檔按 RANGE ▲，依序經過 10、100、200 mA。200 mA 是本練習最高電流；不要把量程切換當成輸出中的調整方式。",
        "Keep OUTPUT off. From 1 mA, press RANGE up through 10, 100 and 200 mA. This trainer caps current at 200 mA. Range switching is not the adjustment method while output is active.",
      ),
      action: tx(
        "按 RANGE ▲ 三次，看到 Rng: 200mA。",
        "Press RANGE up three times until Rng: 200mA.",
      ),
      source: gs + "#page=81",
      section: "§5.2 · lab ceiling",
    },
    {
      title: tx("在 0 mA 開啟 OUTPUT", "Enable OUTPUT at 0 mA"),
      text: tx(
        "先確認 0 mA、200 mA 檔與 30 V LIMIT，再按 OUTPUT。NUM LOCK 若亮著，先按一次退出數字輸入，讓六組 ▲／▼ 回到各位數調整。",
        "Confirm 0 mA, the 200 mA range and 30 V compliance before enabling OUTPUT. If NUM LOCK is lit, switch it off so the six arrow pairs adjust their respective digits.",
      ),
      action: tx(
        "NUM LOCK OFF → OUTPUT ON；來源保持 0 mA。",
        "NUM LOCK OFF → OUTPUT ON; the source remains 0 mA.",
      ),
      source: gs + "#page=84",
      section: "§4.1 / §5.5 · lab sequence",
    },
    {
      title: tx(
        "長按 1 mA 鍵，升到 140 mA",
        "Hold the 1 mA key to reach 140 mA",
      ),
      text: tx(
        "在 200 mA 檔，第三組上方 ▲ 每次增加 1 mA。長按這顆鍵，觀察 0.000 → 140.000 mA。此教學會在 140 mA 停住連按，並阻止 10／100 mA 大步跳變；實機並不保證有此教學鎖定，練習重複速度也不是線圈允許的升降速率。",
        "On the 200 mA range, the third upper arrow adds 1 mA per press. Hold it and watch 0.000 → 140.000 mA. Auto-repeat stops at 140 mA in this exercise; its repeat speed does not specify an allowable coil slew rate.",
      ),
      action: tx(
        "長按上排 3 的 ▲（1 mA），直到 140.000 mA；放開即可停止。",
        "Hold the upper arrow marked 3 (1 mA) until 140.000 mA. Release to stop.",
      ),
      source: gs + "#page=71",
      section: "§4.1 / §5.3 · teaching target",
    },
    {
      title: tx("微調至 140.330 mA", "Fine-adjust to 140.330 mA"),
      text: tx(
        "第四組 ▲ 每次 +0.1 mA，按三次到 140.300 mA；第五組 ▲ 每次 +0.01 mA，再按三次到 140.330 mA。第六組對應 0.001 mA。每一組都調整自己的位數。",
        "The fourth upper arrow adds 0.1 mA: three presses reach 140.300 mA. The fifth adds 0.01 mA: three more reach 140.330 mA. The sixth pair adjusts 0.001 mA. Each pair corresponds to its own digit.",
      ),
      action: tx(
        "+0.1 mA × 3 → +0.01 mA × 3，停在 140.330 mA。",
        "+0.1 mA × 3 → +0.01 mA × 3; stop at 140.330 mA.",
      ),
      source: gs + "#page=71",
      section: "§4.1 / §5.3",
    },
    {
      title: tx("事故示範：誤按 RANGE ▼", "Accident demo: pressing RANGE down"),
      text: tx(
        "只在此事故示範，點擊 RANGE ▼ 會讓 200 mA 檔降到 100 mA 檔。140.330 mA 超過新檔可設定的 120 mA，因此來源設定值瞬間歸零並亮起警示。設定值不等於實際線圈電流；若實際電流快速下降，會產生反衝電壓。其量級要看電感與下降時間，請用下方圖表比較；實機不可刻意重現。一般練習仍鎖住 OUTPUT ON 時的 Range。",
        "Only in this accident demo, RANGE down switches 200 mA to 100 mA. The 140.330 mA value exceeds the new range’s 120 mA maximum, so the demonstration drops instantly to zero and displays a warning. Sudden current change in an inductive load produces induced voltage. Do not reproduce this on hardware. Normal practice still locks Range while OUTPUT is on.",
      ),
      action: tx(
        "確認 140.330 mA 後，按 Pulse Ring 指向的 RANGE ▼，觀察歸零與警示。正常操作：逐步降至 0 → OUTPUT OFF，再換檔。",
        "At 140.330 mA, follow the Pulse Ring to RANGE down and observe zero plus the warning. Normal operation: ramp to zero → OUTPUT OFF, then change range.",
      ),
      source: gs + "#page=81",
      section: "§5.2 · intentional accident simulation",
    },
  ],
  vna: vnaLessons.map((l) => ({
    title: tx(...l.title),
    text: tx(...l.text),
    action: tx(...l.tasks[0]!.label),
    source: `${znaUserManual}#page=${l.page}`,
    section: `p.${l.page}`,
  })),
  quantum: [
    {
      title: tx("先分清 SG 與 QA", "Distinguish SG and QA"),
      text: tx(
        "SG 產生控制訊號；QA 含讀出訊號生成、輸入與分析。SHFQC 面板主要是接頭和指示燈，頻率與 Range 在 LabOne 設定，並沒有這些實體旋鈕。模型熱點帶你切到對應的軟體工作頁。",
        "SG generates control signals; QA provides readout generation, input and analysis. SHFQC has connectors and status LEDs; frequency and range are set in LabOne, not imaginary hardware knobs. Model hotspots open the corresponding software workspace.",
      ),
      action: tx(
        "啟動示範工作階段，點模型的 SG／QA 熱點。",
        "Start the demo session and select the model's SG/QA hotspots.",
      ),
      source: zi + "functional_overview.html",
      section: "Functional Overview",
    },
    {
      title: tx("In/Out：Center 與 Range", "In/Out: Center and Range"),
      text: tx(
        "RF 中心頻率以 200 MHz 調整：SG 0.6–8 GHz、QA 1–8 GHz；RF 輸出 Range −30 到 +10 dBm、5 dB 步進。Range 表示滿幅尺度，不是每種波形的實際平均功率。數位 Offset 在中心附近移頻，本練習限定 ±500 MHz。",
        "RF center frequency changes in 200 MHz steps: SG 0.6–8 GHz, QA 1–8 GHz. RF output Range is −30…+10 dBm in 5 dB steps. Range is a full-scale reference, not every waveform's actual mean power. Digital Offset shifts within the band; training uses ±500 MHz.",
      ),
      action: tx(
        "設定 Center、Offset、Range，觀察中心＋偏移。",
        "Set Center, Offset and Range; inspect center + offset.",
      ),
      source: zi + "functional_description/in_out_tab.html",
      section: "In/Out · RF path",
    },
    {
      title: tx("波形、樣本與幅度", "Waveform, samples and amplitude"),
      text: tx(
        "此處選 Gaussian／Square／Sine 作教學預覽。SG waveform 至少 32 個樣本、以 16 為倍數；幅度使用 0–1 正規化。取樣率可由 2 GSa/s 除以 2 的次方降低。QA 的讀出與積分使用自己的生成器和設定。",
        "Gaussian/Square/Sine are educational waveform presets. SG waveform length is at least 32 samples in multiples of 16, with normalized amplitude 0–1. Sampling rate can be reduced from 2 GSa/s by powers of two. QA has its own readout generator and integration settings.",
      ),
      action: tx(
        "改波形與樣本數，讀取時長與基頻波形。",
        "Change waveform and sample count; inspect duration and baseband.",
      ),
      source: zi + "tutorials/tutorial_awg.html",
      section: "Basic Waveform Playback",
    },
    {
      title: tx("To Device → Run", "To Device → Run"),
      text: tx(
        "在 LabOne，先把 Sequence 編譯／上傳，確認成功，再 Run。此頁 To Device 只檢查並準備本機示範波形，不向任何儀器送資料。修改波形或設定後，練習需要重新準備。QA Readout 以讀出脈衝生成器準備波形。",
        "In LabOne, compile/upload the sequence and confirm success before Run. Here To Device prepares a local demonstration only and sends nothing to an instrument. Changes require preparing again. QA Readout uses its readout pulse generator.",
      ),
      action: tx(
        "開啟示範 Output，按 To Device，再按 Run。",
        "Enable demo Output, press To Device, then Run.",
      ),
      source: zi + "functional_description/awg.html",
      section: "AWG / readout pulse generator",
    },
    {
      title: tx("觸發與 Waiting", "Triggering and Waiting"),
      text: tx(
        "Immediate 直接開始；選外部觸發時，序列會等待事件。真機需確認 Trigger Source、邊緣與接線。本頁的「送出示範觸發」只解除本機 Waiting，不代表輸出實體 TTL。停止播放不等於關閉類比輸出。",
        "Immediate starts directly. An external trigger waits for an event; real operation requires checking source, edge and wiring. Send demo trigger releases local Waiting without emitting physical TTL. Stopping playback is distinct from disabling analog output.",
      ),
      action: tx(
        "Stop，選 External，重新準備並 Run，再送出示範觸發。",
        "Stop, select External, prepare and Run, then send a demo trigger.",
      ),
      source: zi + "tutorials/tutorial_synchronization.html",
      section: "Triggering & Synchronization",
    },
    {
      title: tx("QA：Spectroscopy 與 Readout", "QA: Spectroscopy and Readout"),
      text: tx(
        "Spectroscopy 使用數位振盪器作頻域響應分析；Readout 使用積分權重分析讀出脈衝。此版只示範模式、輸入範圍與積分視窗；不產生真实積分權重，也不假設 LRT 等選配。取得資料時鎖住中心與範圍設定。",
        "Spectroscopy uses a digital oscillator for response analysis; Readout uses integration weights on readout pulses. This version demonstrates modes, input range and an integration window, without real measured weights or assumed LRT options. Center/range controls lock during acquisition.",
      ),
      action: tx(
        "選 QA，開 Input／Output，切換兩種 Application Mode。",
        "Select QA, enable Input/Output and compare Application Modes.",
      ),
      source: zi + "functional_description/qa_setup_tab.html",
      section: "QA Setup",
    },
    {
      title: tx("Result Logger 與 IQ", "Result Logger and IQ"),
      text: tx(
        "Length 是結果個數，Averages 是平均次數；Cyclic 與 Sequential 改變平均順序。圖上的 IQ 點是示範，不代表量子態判讀或實際資料。正式操作須在改中心／範圍後等待至少 0.5 秒，並確認儀器穩定；本頁不模擬真機暖機。",
        "Length is the number of results; Averages is the averaging count. Cyclic and Sequential change averaging order. IQ points are examples, not measured quantum-state discrimination. Real hardware needs at least 0.5 s after center/range changes and confirmed stability; the trainer does not emulate warm-up.",
      ),
      action: tx(
        "設定 Length／Averages，按 Acquire，查看示範 IQ。",
        "Set Length/Averages, press Acquire and inspect demonstration IQ.",
      ),
      source: zi + "functional_description/qa_result_tab.html",
      section: "QA Result / In-Out",
    },
  ],
};
export const messages: Record<string, Text> = {
  dcJumpBlocked: tx(
    "已阻止大幅跳變：教學模式每次電流調整最多 1 mA。請長按第三組 ▲ 累加，再用 0.1／0.01／0.001 mA 鍵微調；數字輸入只記錄目標。",
    "Large jump blocked: this trainer limits each current change to 1 mA. Hold the third upper arrow, then fine-adjust with 0.1 / 0.01 / 0.001 mA keys. Numeric entry only records a target.",
  ),
  remoteDemo: tx(
    "軟體接管示範：REMOTE 燈亮、面板調整鎖住。按 ESC（LOCAL）接回面板；電流與 OUTPUT 不會改變。",
    "Software takeover demo: REMOTE is lit and panel adjustments are locked. Press ESC (LOCAL) to regain panel control; current and OUTPUT remain unchanged.",
  ),
  returnedLocal: tx(
    "ESC（LOCAL）：回到面板控制，REMOTE 燈熄滅。原電流、Range、LIMIT 與 OUTPUT 狀態保留。",
    "ESC (LOCAL): panel control restored; REMOTE is off. Current, Range, LIMIT and OUTPUT are retained.",
  ),
  remoteLocked: tx(
    "REMOTE：面板調整鍵鎖住。先暫停軟體控制，再按 ESC（LOCAL）接回面板；本頁只模擬此狀態。",
    "REMOTE: panel adjustments are locked. Pause software control, then use ESC (LOCAL) to regain the panel. This page simulates this state only.",
  ),
  accidentPrerequisite: tx(
    "先完成 30 V LIMIT、200 mA 檔、OUTPUT ON 與 140.330 mA，才可進行事故示範。",
    "Complete 30 V compliance, 200 mA range, OUTPUT ON and 140.330 mA before the accident demonstration.",
  ),
  rangeAccident: tx(
    "事故示範：來源設定值 140.330 mA → 0 mA。線圈實際電流若快速下降會產生反衝電壓；量級取決於 L 與實際下降時間。",
    "Accident demo: 140.330 mA → 0 mA. The range change abruptly zeroed current; an inductive load can produce a large induced voltage.",
  ),
  powerOff: tx(
    "POWER OFF。按 POWER 開機；輸出保持關閉。",
    "POWER OFF. Press POWER to start; output stays off.",
  ),
  escCleared: tx(
    "ESC：取消未確認輸入，回到來源畫面；輸出值保持不變。",
    "ESC cancels the draft and returns to source display without changing output.",
  ),
  digitMode: tx(
    "NUM LOCK OFF：六組 ▲／▼ 分別增減螢幕上的六個位數。",
    "NUM LOCK OFF: each arrow pair adjusts its corresponding displayed digit.",
  ),
  keypadMode: tx(
    "NUM LOCK ON：上排 1–5／BS，下排 6–0／小數點。ENTER 記錄目標；ESC 取消。",
    "NUM LOCK ON: upper keys 1–5 / BS; lower keys 6–0 / decimal. ENTER records a target; ESC cancels.",
  ),
  limitEdit: tx(
    "LIMIT 編輯：以數字鍵或 ▲／▼ 輸入，ENTER 確認，ESC 取消。",
    "LIMIT edit: use numeric keys or arrows, confirm with ENTER or cancel with ESC.",
  ),
  panelMenu: tx(
    "面板選單預覽。此版先重建按鍵與基本操作；ESC 回到來源畫面。",
    "Panel menu preview. This edition reconstructs keys and basic operations; ESC returns to source.",
  ),
  programScope: tx(
    "PROGRAM / HOLD / STEP / RUN 按鍵已呈現；程式執行尚未模擬，ESC 返回。",
    "PROGRAM / HOLD / STEP / RUN keys are present; program execution is not simulated. ESC returns.",
  ),
  signScope: tx(
    "+/− 可改輸入草稿的符號；本練習僅接受非負來源值。",
    "+/− changes a draft sign; this trainer accepts nonnegative source values.",
  ),
  targetSet: tx(
    "目標已記錄，來源值沒有跳變；請用 +／− 逐步到達。此目標欄位是教學設計，實機 ENTER 會直接更新設定。",
    "Target recorded without a source jump. Use +/− to approach gradually. This target field is a trainer design; real ENTER updates the setpoint directly.",
  ),
  dcReady: tx(
    "先按 POWER，再設定 30 V LIMIT 與 200 mA 檔；在 0 mA 開 OUTPUT。",
    "Confirm zero, 200 mA range and 30 V LIMIT before enabling OUTPUT.",
  ),
  rampDown: tx(
    "先逐步降回 0，再關 OUTPUT。非零輸出禁止直接關閉或重設。",
    "Reduce gradually to zero before switching OUTPUT off. Nonzero output blocks switching off or reset.",
  ),
  zeroOnFirst: tx(
    "從 0 開 OUTPUT 後才能升值。請先開啟 OUTPUT。",
    "Enable OUTPUT at zero before increasing the value.",
  ),
  rangeLocked: tx(
    "OUTPUT ON：禁止換 Range、模式或保護設定。突然歸零可能造成感應電動勢。",
    "OUTPUT ON: range, mode and compliance changes are locked. Abrupt current collapse can induce voltage.",
  ),
  dcCap: tx(
    "設定超出檔位或實驗室上限。電流最高 200 mA、電壓最高 30 V。",
    "Value exceeds its range or lab limit: maximum 200 mA and 30 V.",
  ),
  outputOff: tx(
    "OUTPUT OFF。可設定檔位及保護限制。",
    "OUTPUT OFF. Range and compliance are available.",
  ),
  outputOn: tx(
    "OUTPUT ON，來源值為零。現在可逐步升值。",
    "OUTPUT ON at zero. Increase the source gradually.",
  ),
  modeSet: tx(
    "模式已切換，輸出保持關閉、設定值保持零。",
    "Mode changed with output off and source at zero.",
  ),
  rangeSet: tx(
    "量程已設定。確認 LIMIT 後由零開啟輸出。",
    "Range selected. Confirm LIMIT, then enable output at zero.",
  ),
  levelSet: tx(
    "來源設定值已更新；此數值不是實測負載電流或電壓。",
    "Source setpoint updated; this is not a measured load current or voltage.",
  ),
  fixedLimit: tx(
    "10／100 mV 檔的電流限制固定為 200 mA。",
    "The 10/100 mV ranges have a fixed 200 mA current limit.",
  ),
  limitSet: tx(
    "對稱 LIMIT 已更新。它是保護限制，不是固定輸出。",
    "Symmetric LIMIT updated. It is compliance, not a fixed output.",
  ),
  stepSet: tx(
    "練習步幅已更新；不代表現場允許的升降速率。",
    "Practice increment changed; it is not a prescribed hardware slew rate.",
  ),
  invalidNumber: tx("請輸入有效數值。", "Enter a valid number."),
  vnaReady: tx(
    "選擇掃頻設定，開啟示範 RF，再取得曲線。",
    "Choose sweep settings, enable demo RF, then acquire.",
  ),
  rfFirst: tx("請先開啟示範 RF 輸出。", "Enable demo RF output first."),
  rfOff: tx(
    "類比／RF 示範輸出已關閉。",
    "Analog/RF demonstration output is off.",
  ),
  rfOn: tx(
    "類比／RF 示範輸出已開啟。",
    "Analog/RF demonstration output is on.",
  ),
  holdRf: tx(
    "Sweep 已停止取得；RF 狀態仍保持，請另外關 RF。",
    "Sweep acquisition is on hold; RF is unchanged. Turn RF off separately.",
  ),
  sweepDone: tx(
    "已取得程式生成的示範曲線，非實測。",
    "Generated demonstration trace acquired; not a measurement.",
  ),
  markerSet: tx("Marker 位置已更新。", "Marker position updated."),
  vnaBounds: tx(
    "請保持 Start < Stop，練習範圍 4–8 GHz、功率 −40 到 0 dBm。",
    "Keep Start < Stop in the 4–8 GHz sandbox, with −40…0 dBm power.",
  ),
  vnaSetting: tx(
    "設定已更新；已取得曲線保留到下一次掃描。",
    "Settings updated; captured data remains until the next sweep.",
  ),
  standardDone: tx(
    "虛擬標準件步驟已記錄，尚未產生實際校正係數。",
    "Virtual-standard step recorded; no real calibration coefficients were produced.",
  ),
  calDemo: tx(
    "所選校正類型的虛擬流程已完成。此標記不代表真實儀器已校正。",
    "Selected calibration workflow complete; this does not certify instrument calibration.",
  ),
  calIncomplete: tx(
    "先收集目前校正類型與埠集合所需的全部虛擬標準件。",
    "Collect all virtual standards required for the current calibration type and ports first.",
  ),
  calReset: tx("校正練習已清除。", "Calibration exercise cleared."),
  calChanged: tx(
    "掃頻設定改變；本沙盒需重新完成校正練習。",
    "Sweep settings changed; repeat this sandbox's calibration exercise.",
  ),
  quantumReady: tx(
    "先啟動本機 LabOne 示範工作階段。",
    "Start the local LabOne demonstration session.",
  ),
  sessionFirst: tx("請先啟動示範工作階段。", "Start the demo session first."),
  sessionReady: tx(
    "DEMO 工作階段已就緒；沒有連線到實體儀器。",
    "DEMO session ready; no physical instrument is connected.",
  ),
  sessionClosed: tx("本機示範工作階段已關閉。", "Local demo session closed."),
  inputSet: tx("示範 QA Input 狀態已更新。", "Demo QA Input state updated."),
  uploaded: tx(
    "本機示範波形已準備。Compiler／Upload 狀態只代表此練習。",
    "Local waveform prepared. Compiler/Upload status applies only to this exercise.",
  ),
  uploadFirst: tx(
    "先開 Output，按 To Device 準備波形，再 Run。",
    "Enable Output and prepare with To Device before Run.",
  ),
  waitingTrigger: tx(
    "Waiting：等待示範外部觸發。",
    "Waiting for a demo external trigger.",
  ),
  waveRunning: tx(
    "本機示範序列正在播放。",
    "Local demonstration sequence is playing.",
  ),
  quantumStopped: tx(
    "播放／取得已停止；Output 開關仍獨立。",
    "Playback/acquisition stopped; Output remains separate.",
  ),
  notWaiting: tx(
    "目前沒有等待觸發的序列。",
    "No sequence is waiting for a trigger.",
  ),
  qaPrerequisite: tx(
    "QA 需 Input／Output ON；Readout 另需先準備讀出脈衝。",
    "QA needs Input and Output on; Readout also needs a prepared pulse.",
  ),
  acquiring: tx(
    "正在生成示範結果；中心與範圍設定已鎖住。",
    "Generating example results; center/range settings are locked.",
  ),
  resultsDemo: tx(
    "示範 IQ 結果已產生；非實測、非量子態判定。",
    "Example IQ results generated; not measured data or quantum-state discrimination.",
  ),
  stopFirst: tx(
    "先 Stop 序列／取得，再修改設定。",
    "Stop playback/acquisition before changing settings.",
  ),
  quantumBounds: tx(
    "超出此教學範圍，請核對單位、步進與樣本倍數。",
    "Outside the teaching range; check units, steps and sample multiples.",
  ),
  quantumSetting: tx(
    "設定已更新；請重新 To Device 準備示範。",
    "Settings changed; prepare again with To Device.",
  ),
  channelSet: tx(
    "工作通道已切換，示範輸出與輸入已關閉。",
    "Channel changed; demo inputs and outputs are off.",
  ),
};
