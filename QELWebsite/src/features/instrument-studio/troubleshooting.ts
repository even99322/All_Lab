import type { Text } from "./content";
import type { Instrument } from "./state";

export type TroubleshootingItem = {
  id: string;
  title: Text;
  steps: Text[];
  reference: { url: string; label: Text };
  video?: boolean;
};
// Real instrument problems only. Manufacturer references reviewed 2026-10-17.
// No browser-trainer bounds, progress checks, local presets or simulated measurements.
export const troubleshooting: Record<Instrument, TroubleshootingItem[]> = {
  dc: [
    {
      id: "dc-power",
      title: {
        "zh-TW": "真機無法開機",
        en: "Hardware will not power on",
      },
      steps: [
        {
          "zh-TW": "核對插座供電、電源線與機身標示的供電額定值。",
          en: "Check mains, cable and the unit’s rated supply.",
        },
        {
          "zh-TW": "仍無法啟動時，交由負責人檢修；不要反覆開關。",
          en: "If startup still fails, request service rather than repeatedly cycling power.",
        },
      ],
      reference: {
        url: "https://cdn.tmi.yokogawa.com/1/6218/files/IMGS210-01EN.pdf#page=174",
        label: {
          "zh-TW": "原廠手冊 · §14.1 / §3.3",
          en: "Manufacturer manual · §14.1 / §3.3",
        },
      },
    },
    {
      id: "dc-display",
      title: {
        "zh-TW": "螢幕黑屏，但 NUM LOCK 燈閃爍",
        en: "Blank display with blinking NUM LOCK",
      },
      steps: [
        {
          "zh-TW": "這可能只是顯示關閉；按任一鍵喚回畫面。",
          en: "Press a key to wake a disabled display.",
        },
        {
          "zh-TW": "未恢復時，按手冊的顯示設定與故障排查確認。",
          en: "If still blank, check display settings and troubleshooting.",
        },
      ],
      reference: {
        url: "https://cdn.tmi.yokogawa.com/1/6218/files/IMGS210-01EN.pdf#page=174",
        label: {
          "zh-TW": "原廠手冊 · §14.1 / §9.4",
          en: "Manufacturer manual · §14.1 / §9.4",
        },
      },
    },
    {
      id: "dc-remote",
      title: {
        "zh-TW": "面板按鍵不作用，REMOTE 亮著",
        en: "Panel keys inactive with REMOTE lit",
      },
      steps: [
        {
          "zh-TW": "按 ESC / LOCAL 回到本機控制。",
          en: "Press ESC / LOCAL to restore panel control.",
        },
        {
          "zh-TW": "若被控制端 Local Lockout 鎖住，請控制端操作者解除。",
          en: "Have the controller operator release Local Lockout if active.",
        },
      ],
      reference: {
        url: "https://cdn.tmi.yokogawa.com/1/6218/files/IMGS210-01EN.pdf#page=135",
        label: {
          "zh-TW": "原廠手冊 · §12.1 / §14.1",
          en: "Manufacturer manual · §12.1 / §14.1",
        },
      },
    },
    {
      id: "dc-reading",
      title: {
        "zh-TW": "輸出或讀值異常、漂移或振盪",
        en: "Unusual, drifting or oscillating output / reading",
      },
      steps: [
        {
          "zh-TW": "依手冊完成 60 分鐘暖機，並檢查環境溫度與雜訊。",
          en: "Allow 60 minutes warm-up; check temperature and noise.",
        },
        {
          "zh-TW": "確認負載額定範圍、接點與接線；手冊建議使用雙絞線。",
          en: "Check load ratings, contacts and wiring; use twisted-pair leads.",
        },
      ],
      reference: {
        url: "https://cdn.tmi.yokogawa.com/1/6218/files/IMGS210-01EN.pdf#page=174",
        label: {
          "zh-TW": "原廠手冊 · §14.1 / §3.5",
          en: "Manufacturer manual · §14.1 / §3.5",
        },
      },
    },
    {
      id: "dc-load",
      title: {
        "zh-TW": "OUTPUT 自動關閉，顯示 abnormal load",
        en: "OUTPUT trips with an abnormal-load message",
      },
      steps: [
        {
          "zh-TW": "停止升值，確認負載在儀器容許範圍內。",
          en: "Stop increasing output and check permissible load limits.",
        },
        {
          "zh-TW": "交由負責人檢查接線與負載；勿只調高 LIMIT。",
          en: "Have the supervisor check wiring and load; do not simply raise LIMIT.",
        },
      ],
      reference: {
        url: "https://cdn.tmi.yokogawa.com/1/6218/files/IMGS210-01EN.pdf#page=174",
        label: {
          "zh-TW": "原廠手冊 · §14.1 / §3.1",
          en: "Manufacturer manual · §14.1 / §3.1",
        },
      },
    },
    {
      id: "dc-temperature",
      title: {
        "zh-TW": "出現 Abnormal Temperature 過溫訊息",
        en: "Abnormal Temperature warning",
      },
      steps: [
        {
          "zh-TW": "檢查進氣口、散熱孔是否被遮住，保留手冊要求的散熱空間。",
          en: "Clear blocked ventilation and maintain the specified clearance.",
        },
        {
          "zh-TW": "冷卻後仍重複出現時，停止使用並聯絡儀器負責人。",
          en: "If it recurs after cooling, stop use and request service.",
        },
      ],
      reference: {
        url: "https://cdn.tmi.yokogawa.com/1/6218/files/IMGS210-01EN.pdf#page=175",
        label: {
          "zh-TW": "原廠手冊 · §14.1 / §3.1–3.2",
          en: "Manufacturer manual · §14.1 / §3.1–3.2",
        },
      },
    },
  ],
  vna: [
    {
      id: "vna-remote",
      title: {
        "zh-TW": "觸控或面板無法操作，儀器在遠端模式",
        en: "Controls unavailable in remote mode",
      },
      steps: [
        {
          "zh-TW": "確認是否正由控制程式操作；使用 Go to Local 回到面板。",
          en: "Check controller ownership; use Go to Local for panel control.",
        },
        {
          "zh-TW": "遠端程式仍在執行時，先與操作者協調。",
          en: "Coordinate with its operator if automation is still running.",
        },
      ],
      reference: {
        url: "https://scdn.rohde-schwarz.com/ur/pws/dl_downloads/pdm/cl_manuals/user_manual/1178_6462_01/ZNA_UserManual_en_41.pdf#page=1045",
        label: {
          "zh-TW": "原廠手冊 · §6.1.4.2",
          en: "Manufacturer manual · §6.1.4.2",
        },
      },
    },
    {
      id: "vna-acquisition",
      title: {
        "zh-TW": "沒有新曲線，或掃描一直等待",
        en: "No new trace / sweep remains waiting",
      },
      steps: [
        {
          "zh-TW":
            "核對通道的 Sweep Control 與 Trigger；Hold 或等待觸發不會連續更新。",
          en: "Check Sweep Control and Trigger; Hold or trigger-wait prevents updates.",
        },
        {
          "zh-TW": "確認 RF 狀態及 DUT 額定條件，再依量測需求啟動掃描。",
          en: "Verify RF and DUT limits before restarting the intended sweep.",
        },
      ],
      reference: {
        url: "https://scdn.rohde-schwarz.com/ur/pws/dl_downloads/pdm/cl_manuals/user_manual/1178_6462_01/ZNA_UserManual_en_41.pdf#page=112",
        label: {
          "zh-TW": "原廠手冊 · §4.1.4 / §5.10",
          en: "Manufacturer manual · §4.1.4 / §5.10",
        },
      },
    },
    {
      id: "vna-overload",
      title: {
        "zh-TW": "接收端過載保護觸發，RF 被關閉",
        en: "Receiver overload trips protection / RF turns off",
      },
      steps: [
        {
          "zh-TW": "降低該測試埠的實際 RF 輸入電平。",
          en: "Reduce the affected port’s RF input level.",
        },
        {
          "zh-TW": "檢查外接放大器，排除過載後再恢復量測。",
          en: "Check external amplifiers before resuming measurements.",
        },
      ],
      reference: {
        url: "https://scdn.rohde-schwarz.com/ur/pws/dl_downloads/pdm/cl_manuals/user_manual/1178_6462_01/ZNA_UserManual_en_41.pdf#page=2000",
        label: {
          "zh-TW": "原廠手冊 · §9.1.1",
          en: "Manufacturer manual · §9.1.1",
        },
      },
    },
    {
      id: "vna-temperature",
      title: {
        "zh-TW": "儀器溫度過高警告",
        en: "Instrument temperature warning",
      },
      steps: [
        {
          "zh-TW": "降低環境溫度，確認機殼散熱孔沒有受阻。",
          en: "Lower ambient temperature and clear ventilation.",
        },
        {
          "zh-TW": "反覆警告時停止量測；不要繞過儀器的保護關機。",
          en: "Stop measurements if repeated; do not bypass protective shutdown.",
        },
      ],
      reference: {
        url: "https://scdn.rohde-schwarz.com/ur/pws/dl_downloads/pdm/cl_manuals/user_manual/1178_6462_01/ZNA_UserManual_en_41.pdf#page=2000",
        label: {
          "zh-TW": "原廠手冊 · §9.1.1",
          en: "Manufacturer manual · §9.1.1",
        },
      },
    },
    {
      id: "vna-reference",
      title: {
        "zh-TW": "外部參考頻率無法鎖定",
        en: "External reference will not lock",
      },
      steps: [
        {
          "zh-TW": "確認是否啟用了 External Reference。",
          en: "Check whether External Reference is selected.",
        },
        {
          "zh-TW": "核對外部參考訊號的頻率、電平與連線。",
          en: "Check the supplied reference frequency, level and connection.",
        },
      ],
      reference: {
        url: "https://scdn.rohde-schwarz.com/ur/pws/dl_downloads/pdm/cl_manuals/user_manual/1178_6462_01/ZNA_UserManual_en_41.pdf#page=2000",
        label: {
          "zh-TW": "原廠手冊 · §9.1.1",
          en: "Manufacturer manual · §9.1.1",
        },
      },
    },
    {
      id: "vna-level",
      title: {
        "zh-TW": "埠電平控制不穩，掃描被停止",
        en: "Unstable port level control stops the sweep",
      },
      steps: [
        {
          "zh-TW": "檢查入射波 aᵢ 的訊號路徑，特別是外接元件。",
          en: "Check the incident-wave aᵢ path, especially external components.",
        },
        {
          "zh-TW":
            "排除問題後，依手冊執行 Channel → Sweep → Sweep Control → Restart Sweep。",
          en: "After correction, use Channel → Sweep → Sweep Control → Restart Sweep.",
        },
      ],
      reference: {
        url: "https://scdn.rohde-schwarz.com/ur/pws/dl_downloads/pdm/cl_manuals/user_manual/1178_6462_01/ZNA_UserManual_en_41.pdf#page=2001",
        label: {
          "zh-TW": "原廠手冊 · §9.1.2",
          en: "Manufacturer manual · §9.1.2",
        },
      },
    },
    {
      id: "vna-calibration",
      title: {
        "zh-TW": "校正顯示 Cal Off 或 Cal int",
        en: "Calibration shows Cal Off or Cal int",
      },
      steps: [
        {
          "zh-TW":
            "Cal Off 表示未套用修正；核對目前通道的校正資料與 User Cal Active。",
          en: "For Cal Off, check channel calibration and User Cal Active.",
        },
        {
          "zh-TW":
            "Cal int 表示插值，不等於硬體故障；核對變更後的掃頻設定，必要時重新校正。",
          en: "Cal int means interpolation, not hardware failure. Check changed sweep settings; recalibrate if required.",
        },
      ],
      reference: {
        url: "https://scdn.rohde-schwarz.com/ur/pws/dl_downloads/pdm/cl_manuals/user_manual/1178_6462_01/ZNA_UserManual_en_41.pdf#page=211",
        label: {
          "zh-TW": "原廠手冊 · §4.5.4 / §5.10.1",
          en: "Manufacturer manual · §4.5.4 / §5.10.1",
        },
      },
      video: true,
    },
  ],
  quantum: [
    {
      id: "quantum-power",
      title: {
        "zh-TW": "SHFQC 真機無法開機",
        en: "SHFQC hardware will not power on",
      },
      steps: [
        {
          "zh-TW": "核對儀器的電源連接與供電。",
          en: "Check the instrument’s power connection and supply.",
        },
        {
          "zh-TW":
            "手冊列出的保險絲檢查，交由合格人員依程序處理；不要自行拆機。",
          en: "Have qualified staff follow the manual’s fuse-check procedure; do not open the unit.",
        },
      ],
      reference: {
        url: "https://docs.zhinst.com/shfqc_user_manual/getting_started/trouble_shooting.html",
        label: {
          "zh-TW": "原廠手冊 · Troubleshooting · Power",
          en: "Manufacturer manual · Troubleshooting · Power",
        },
      },
    },
    {
      id: "quantum-labone",
      title: {
        "zh-TW": "控制電腦的 LabOne 開不起來或停在空白頁",
        en: "LabOne will not open / remains idle on the control computer",
      },
      steps: [
        {
          "zh-TW": "在控制電腦確認 LabOne Data Server 與 Web Server 都在執行。",
          en: "On the control computer, verify LabOne Data Server and Web Server are running.",
        },
        {
          "zh-TW":
            "服務正常卻沒開啟介面時，在同一台電腦的瀏覽器輸入 127.0.0.1:8006。",
          en: "If both run but no interface opens, enter 127.0.0.1:8006 on that computer.",
        },
      ],
      reference: {
        url: "https://docs.zhinst.com/shfqc_user_manual/getting_started/trouble_shooting.html",
        label: {
          "zh-TW": "原廠手冊 · Troubleshooting · LabOne",
          en: "Manufacturer manual · Troubleshooting · LabOne",
        },
      },
    },
    {
      id: "quantum-device",
      title: {
        "zh-TW": "Available Devices 找不到儀器",
        en: "Instrument missing from Available Devices",
      },
      steps: [
        {
          "zh-TW": "確認 1GbE 網路連接及控制電腦的網路設定。",
          en: "Check the 1GbE connection and control-computer network settings.",
        },
        {
          "zh-TW":
            "仍找不到時，依連線手冊用 USB 直連控制電腦，協助區分網路問題。",
          en: "Following the connection guide, try direct USB to distinguish a network problem.",
        },
      ],
      reference: {
        url: "https://docs.zhinst.com/shfqc_user_manual/getting_started/device_connectivity.html",
        label: {
          "zh-TW": "原廠手冊 · Troubleshooting / Connecting to the Instrument",
          en: "Manufacturer manual · Troubleshooting / Connecting to the Instrument",
        },
      },
    },
    {
      id: "quantum-output",
      title: {
        "zh-TW": "真機沒有輸出訊號",
        en: "No output signal from the instrument",
      },
      steps: [
        {
          "zh-TW": "在 Output / In-Out 頁檢查正確通道的輸出開關。",
          en: "In Output / In-Out, check the intended channel’s output switch.",
        },
        {
          "zh-TW": "依實際接線確認通道，不要只查看另一個 SG 或 QA 通道。",
          en: "Match the channel to the physical wiring, rather than checking another SG or QA channel.",
        },
      ],
      reference: {
        url: "https://docs.zhinst.com/shfqc_user_manual/getting_started/trouble_shooting.html",
        label: {
          "zh-TW": "原廠手冊 · Troubleshooting · Output",
          en: "Manufacturer manual · Troubleshooting · Output",
        },
      },
    },
    {
      id: "quantum-status",
      title: {
        "zh-TW": "量測結果異常或不可預期",
        en: "Unpredictable measurement behavior",
      },
      steps: [
        {
          "zh-TW": "查看 Status 頁的紅色警告與黃色歷史警告。",
          en: "Inspect red active warnings and yellow historical flags in Status.",
        },
        {
          "zh-TW": "記錄對應訊息，按手冊處理其原因後再量測。",
          en: "Record the indicated warning and address its cause before measuring again.",
        },
      ],
      reference: {
        url: "https://docs.zhinst.com/shfqc_user_manual/getting_started/trouble_shooting.html",
        label: {
          "zh-TW": "原廠手冊 · Troubleshooting · Status",
          en: "Manufacturer manual · Troubleshooting · Status",
        },
      },
    },
    {
      id: "quantum-slow",
      title: {
        "zh-TW": "LabOne 畫面很慢，瀏覽器 CPU 使用率高",
        en: "Slow LabOne interface / high browser CPU usage",
      },
      steps: [
        {
          "zh-TW": "依手冊確認用於 LabOne 的瀏覽器已啟用硬體加速。",
          en: "Verify hardware acceleration in the browser used for LabOne.",
        },
        {
          "zh-TW": "設定位置依作業系統與顯示卡而異；再核對其顯示驅動設定。",
          en: "Its location depends on the operating system and graphics driver; check those settings.",
        },
      ],
      reference: {
        url: "https://docs.zhinst.com/shfqc_user_manual/getting_started/trouble_shooting.html",
        label: {
          "zh-TW": "原廠手冊 · Troubleshooting · Browser performance",
          en: "Manufacturer manual · Troubleshooting · Browser performance",
        },
      },
    },
    {
      id: "quantum-qa-timeout",
      title: {
        "zh-TW": "QA Result Logger 一直等待或 timeout",
        en: "QA Result Logger waits indefinitely / times out",
      },
      steps: [
        {
          "zh-TW": "確認 Sequencer 與觸發實際產生了 Length × Averages 次讀取。",
          en: "Check that the sequencer and triggers actually generate Length × Averages readouts.",
        },
        {
          "zh-TW":
            "讀取次數不足會無法完成；核對觸發事件與讀取重複速率是否符合該機型手冊。",
          en: "Insufficient readouts prevent completion. Check trigger events and the model’s supported readout repetition timing.",
        },
      ],
      reference: {
        url: "https://docs.zhinst.com/shfqc_user_manual/functional_description/qa_result_tab.html",
        label: {
          "zh-TW": "原廠手冊 · QA Result · Description",
          en: "Manufacturer manual · QA Result · Description",
        },
      },
    },
  ],
};

export function findTroubleshooting(
  instrument: Instrument,
  query: string,
): TroubleshootingItem[] {
  const tokens = query
    .normalize("NFKC")
    .trim()
    .toLocaleLowerCase()
    .split(/\s+/)
    .filter(Boolean);
  return troubleshooting[instrument].filter((item) => {
    const words = [item.title, ...item.steps]
      .flatMap((text) => [text["zh-TW"], text.en])
      .join(" ")
      .normalize("NFKC")
      .toLocaleLowerCase();
    return tokens.every((token) => words.includes(token));
  });
}

export type LastResortGuidance = {
  title: Text;
  condition: Text;
  action: Text;
  caution: Text;
  reference: { url: string; label: Text };
};
// User-requested real-hardware fallback, separated from normal trainer actions.
// Never bypass the GS200 reducer’s nonzero-output interlock.
export const lastResortGuidance: Partial<
  Record<Instrument, LastResortGuidance>
> = {
  dc: {
    title: {
      "zh-TW": "最後手段：關閉 DC POWER",
      en: "Last resort: shut down DC power",
    },
    condition: {
      "zh-TW": "只有上述排查都無法解決、已束手無策時，才考慮關閉 DC POWER。",
      en: "Consider shutting down DC POWER only when all checks above have failed and no normal recovery remains.",
    },
    action: {
      "zh-TW":
        "若仍能操作，先逐步降至零、關閉 OUTPUT，再關 POWER。若連降流或 OUTPUT 都無法控制，請由儀器負責人依現場緊急斷電程序處理，不可自行把帶載斷電當成通用解法。",
      en: "If control remains available, ramp gradually to zero, turn OUTPUT off, then switch POWER off. If ramp-down or OUTPUT control is unresponsive, have the instrument supervisor follow the bench emergency power-down procedure; do not treat a live-load power cut as a universal fix.",
    },
    caution: {
      "zh-TW":
        "這是束手無策時才使用的最後手段，不是日常關機方式。OUTPUT 開啟時切斷電源可能損壞電源與負載；線圈突然斷流也可能產生反衝電壓。",
      en: "This is a last resort when normal options are exhausted, not routine shutdown. Cutting power with OUTPUT on can damage the source and load; abrupt coil-current interruption can also induce voltage.",
    },
    reference: {
      url: "https://cdn.tmi.yokogawa.com/1/6218/files/IMGS210-01EN.pdf#page=64",
      label: {
        "zh-TW": "GS200 手冊 · 關閉電源注意事項 §3.4",
        en: "GS200 manual · power-off precautions §3.4",
      },
    },
  },
  vna: {
    title: {
      "zh-TW": "最後手段：長按電源鍵強制關機",
      en: "Last resort: hold the power key to force shutdown",
    },
    condition: {
      "zh-TW":
        "只有整個 VNA 操作介面與所有顯示畫面都卡死、按鍵無回應，而且上述排查與正常關機都無法執行時，才使用強制關機。單一曲線不更新或 Hold 不屬於這種情況。",
      en: "Use forced shutdown only if the whole VNA interface and all displays are frozen, controls do not respond, and the checks above plus normal shutdown cannot be completed. A stale trace or Hold alone does not qualify.",
    },
    action: {
      "zh-TW":
        "依該機型的現場操作規範，長按前面板待機／電源鍵，直到儀器強制關機；不要反覆開關電源。重新開機後核對設定、RF 輸出與校正狀態，再恢復量測。",
      en: "Following the procedure for the actual model, hold the front-panel standby / power key until the instrument shuts down. Avoid repeated power cycling. After restarting, verify settings, RF output and calibration before resuming measurements.",
    },
    caution: {
      "zh-TW":
        "這是束手無策時才使用的最後手段，不是日常關機方式。強制關機可能遺失未儲存的資料與設定；能正常關機時，應優先正常關機。",
      en: "This is a last resort when normal options are exhausted, not routine shutdown. Forced shutdown can lose unsaved data and settings; use normal shutdown whenever it remains available.",
    },
    reference: {
      url: "https://scdn.rohde-schwarz.com/ur/pws/dl_downloads/pdm/cl_manuals/getting_started/1178_6456_01/ZNA_GettingStarted_en_27.pdf#page=18",
      label: {
        "zh-TW": "ZNA 手冊 · 正常關機與資料損失注意事項 §3.7",
        en: "ZNA manual · normal shutdown and data-loss precautions §3.7",
      },
    },
  },
};
