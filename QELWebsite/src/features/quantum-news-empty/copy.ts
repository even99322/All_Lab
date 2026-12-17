import { useI18n } from "../../i18n/useI18n";
const effects = [
  [
    "Schrödinger’s Announcement",
    "薛丁格的公告",
    "Before you opened this page, the announcement might have existed. Or it might not.",
    "在你打開這個頁面之前，公告可能存在，也可能不存在。",
    "Observation: no announcements at present.",
    "觀測結果：目前暫無公告。",
  ],
  [
    "Announcement Vacuum State",
    "公告真空態",
    "The announcement field is currently in its vacuum state.",
    "公告場目前處於真空態。",
    "No new message excitations detected.",
    "尚未偵測到新的消息激發。",
  ],
  [
    "Zero Coupling",
    "零耦合",
    "The coupling between news and visitors is currently zero.",
    "目前公告與訪客之間的耦合強度為零。",
    "g = 0. No new messages exchanged for now.",
    "g = 0，暫時沒有新消息交換。",
  ],
  [
    "Announcement Wavefunction",
    "公告波函數",
    "We tried measuring the probability distribution of the latest announcement.",
    "我們試著測量最新公告的機率分布。",
    "No observable new announcements at present.",
    "目前沒有可觀測的新公告。",
  ],
  [
    "No Resonance Detected",
    "未偵測到共振",
    "We scanned the entire announcement spectrum.",
    "已掃描整個公告頻譜。",
    "No new resonance peaks. No new messages.",
    "沒有發現新的共振峰或消息。",
  ],
  [
    "Coherent Perfect Absorption",
    "相干完美吸收",
    "All the new messages seem to have reached coherent perfect absorption.",
    "所有新消息似乎都達成了相干完美吸收。",
    "Output announcements: 0.",
    "輸出公告數量：0。",
  ],
  [
    "Announcement Dark State",
    "公告暗態",
    "The latest news may be in a dark state, temporarily decoupled from the outside world.",
    "最新消息可能正處於暗態，暫時不與外界耦合。",
    "There are currently no public announcements.",
    "目前沒有可公開的公告。",
  ],
  [
    "Announcement Bandgap",
    "公告能隙",
    "The news frequency happens to fall inside the announcement bandgap.",
    "目前的消息頻率剛好落在公告能隙中。",
    "No new messages propagating here for now.",
    "暫無新消息傳播至此。",
  ],
  [
    "Uncertainty Principle",
    "公告不確定性原理",
    "We cannot precisely know both the content and the release time of the next announcement.",
    "我們無法同時精確知道下一則公告的內容與發布時間。",
    "One thing is certain: there is no new announcement.",
    "但可以確定：目前沒有新公告。",
  ],
  [
    "No Transition Yet",
    "尚未發生躍遷",
    "The announcement system remains in its ground state. No new transition observed.",
    "公告系統仍停留在基態，尚未觀測到新的躍遷。",
    "No new messages at present.",
    "目前暫無消息。",
  ],
] as const;
export const words = {
  empty: ["No news or announcements at the moment.", "目前暫無消息與公告。"],
  loading: ["Loading announcements…", "正在載入消息與公告⋯"],
  error: [
    "Announcements could not be loaded. Please try again.",
    "消息與公告載入失敗，請重試。",
  ],
  retry: ["Try again", "重試"],
  observe: ["Observe", "觀測開箱"],
  close: ["Close box", "關閉觀測箱"],
  box: [
    "An observation box, closed until observed.",
    "觀測前封閉的量子觀測箱。",
  ],
  vacuum: [
    "A conceptual vacuum state, not a numerical simulation of quantum vacuum.",
    "真空態概念示意，並非量子真空的數值模擬。",
  ],
  coupling: ["Illustrative coupling", "示意耦合強度"],
  couplingNote: [
    "The slider changes the illustration only; it does not create or deliver news.",
    "滑桿只改變示意連線，不會產生或傳送公告。",
  ],
  position: ["Observation position", "觀測位置"],
  wave: ["Illustrative Wavefunction", "Illustrative Wavefunction · 波函數示意"],
  waveNote: [
    "A dimensionless Gaussian probability density; no measured news or experimental data.",
    "無因次高斯機率密度示意，不代表公告機率或實驗數據。",
  ],
  scan: ["Scan Spectrum", "掃描頻譜"],
  scanning: ["SCANNING…", "掃描中⋯"],
  scanNote: [
    "Illustrative spectrum; the flat line is not experimental data.",
    "頻譜概念示意；平坦曲線不是實驗數據。",
  ],
  replay: ["Replay", "重播"],
  cpaNote: [
    "Ideal CPA: equal, in-phase inputs with matched loss. Energy is dissipated in the system, not destroyed. Schematic only.",
    "理想 CPA：等振幅、同相位入射且損耗匹配。能量在系統內耗散，並非憑空消失。此為概念示意。",
  ],
  dissipation: ["Dissipation", "能量耗散"],
  darkNote: [
    "A decoupled mode: the outside signal passes without radiation from the centre. Conceptual illustration.",
    "解耦模態示意：外部訊號通過，中央不向外輻射。",
  ],
  frequency: ["Relative frequency", "相對頻率"],
  stop: ["STOPBAND · REFLECTION", "STOPBAND · 反射"],
  pass: ["PASSBAND", "PASSBAND · 傳播"],
  bandNote: [
    "Conceptual periodic medium: an evanescent envelope and reflection in the stopband, not absorption. No calculated band structure.",
    "週期介質概念示意：阻帶內為衰減包絡與反射，不等同吸收；此圖不是求解的能帶結構。",
  ],
  width: ["Distribution width", "分布寬度"],
  uncertaintyNote: [
    "A humorous analogy only. Announcement content and release time are not quantum conjugate observables.",
    "僅為幽默類比。公告內容與發布時間並非量子共軛觀測量。",
  ],
  excite: ["Excite", "激發"],
  ground: ["Ground state", "基態"],
  transitionNote: [
    "Illustrative excitation and relaxation; no announcement is created.",
    "激發與弛緩概念動畫，不會新增公告。",
  ],
  pause: ["Pause motion", "暫停動畫"],
  play: ["Play motion", "播放動畫"],
  schematic: [
    "A little physics humour. Illustrations only.",
    "一點物理幽默，所有畫面皆為概念示意。",
  ],
} as const;
export type Word = keyof typeof words;
export function useQuantumText() {
  const { locale } = useI18n();
  const language = locale === "en" ? 0 : 1;
  return (key: Word) => words[key][language];
}
export function effectCopy(index: number, english: boolean) {
  const e = effects[index];
  if (!e) throw new RangeError("Unknown quantum effect.");
  return {
    title: e[0],
    name: e[1],
    joke: e[english ? 2 : 3],
    result: e[english ? 4 : 5],
  };
}
