import type {
  ImageReference,
  LocaleText,
} from "../../../content/schema/content";
type Instrument = {
  id: string;
  name: LocaleText;
  detail?: LocaleText;
  image?: ImageReference;
};
/** Equipment labels from the supplied QEL page; photos supplied by the user. */
export const catalog: Instrument[] = [
  {
    id: "vna",
    image: {
      src: "/instruments/vna.png",
      alt: {
        "zh-TW": "Rohde & Schwarz ZNA 向量網路分析儀，接有四條藍色微波線",
        en: "Rohde & Schwarz ZNA vector network analyzer with four blue microwave cables",
      },
    },
    name: { "zh-TW": "向量網路分析儀", en: "Vector Network Analyzer" },
  },
  {
    id: "quantum-controller",
    image: {
      src: "/instruments/quantum-controller.png",
      alt: {
        "zh-TW": "Zurich Instruments SHFQC 量子控制器",
        en: "Zurich Instruments SHFQC quantum controller",
      },
    },
    name: { "zh-TW": "量子控制器", en: "Quantum Controller" },
    detail: {
      "zh-TW": "任意波形產生器＋量子分析儀",
      en: "Arbitrary Waveform Generator + Quantum Analyzer",
    },
  },
  {
    id: "spectrum-analyzer",
    image: {
      src: "/instruments/spectrum-analyzer.png",
      alt: {
        "zh-TW": "Keysight EXA 頻譜分析儀",
        en: "Keysight EXA spectrum analyzer",
      },
    },
    name: { "zh-TW": "頻譜分析儀", en: "Spectrum Analyzer" },
  },
  {
    id: "rf-signal-generator-1",
    image: {
      src: "/instruments/rf-signal-generator-1.png",
      alt: {
        "zh-TW": "Rohde & Schwarz SGMA RF 訊號源",
        en: "Rohde & Schwarz SGMA RF signal source",
      },
    },
    name: { "zh-TW": "RF 訊號產生器", en: "RF Signal Generator" },
  },
  {
    id: "rf-signal-generator-2",
    image: {
      src: "/instruments/rf-signal-generator-2.png",
      alt: {
        "zh-TW": "Keysight EXG RF 訊號產生器",
        en: "Keysight EXG RF signal generator",
      },
    },
    name: { "zh-TW": "RF 訊號產生器", en: "RF Signal Generator" },
  },
  {
    id: "dc-source",
    image: {
      src: "/instruments/dc-source.png",
      alt: {
        "zh-TW": "四台 YOKOGAWA GS200 DC 電源",
        en: "Four YOKOGAWA GS200 DC sources",
      },
    },
    name: { "zh-TW": "DC 電源", en: "DC Source" },
  },
  {
    id: "electromagnet",
    name: { "zh-TW": "電磁鐵", en: "Electromagnet" },
  },
];
export const codeGeneratorPhotos: { id: string; image?: ImageReference }[] = [
  {
    id: "code-generator-1",
    image: {
      src: "/people/code-generator-1.png",
      alt: {
        "zh-TW": "Code Generator 人物照片 1",
        en: "Code Generator portrait 1",
      },
    },
  },
  { id: "code-generator-2" },
  {
    id: "code-generator-3",
    image: {
      src: "/people/code-generator-3.png",
      alt: { "zh-TW": "Code Generator 圖像 3", en: "Code Generator image 3" },
      fit: "cover",
    },
  },
];
