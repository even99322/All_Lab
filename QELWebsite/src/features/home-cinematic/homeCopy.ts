import type { TopicId } from "../research-topics/content";

type Text = { "zh-TW": string; en: string };

/** Home page copy that is specific to the cinematic layout. */
export const homeCopy = {
  lab: {
    "zh-TW": "國立中正大學物理學系　量子工程實驗室",
    en: "Quantum Engineering Lab · Department of Physics, National Chung Cheng University",
  },
  heroBody: {
    "zh-TW":
      "微波共振、磁振子與開放系統的波動物理。滑鼠或手指劃過畫面，可以推開粒子。",
    en: "Microwave resonances, magnons and wave physics of open systems. Move the pointer or a finger across the screen to push the particles.",
  },
  heroNote: {
    "zh-TW":
      "畫面：自旋繞著磁場方向旋進，相位沿空間傳開形成自旋波；自旋波的量子就是磁振子（示意）。",
    en: "Pictured: spins precess around the field and the phase travels through space as a spin wave, whose quantum is the magnon (illustration).",
  },
  microKicker: { "zh-TW": "微波", en: "Microwaves" },
  microTitle: [
    { "zh-TW": "讓微波光子，", en: "Let microwave photons" },
    { "zh-TW": "遇見磁振子。", en: "meet magnons." },
  ],
  microBody: {
    "zh-TW":
      "以微波共振與 YIG 磁振子的相干耦合，研究混合模態、能量交換與開放系統。",
    en: "Coherent coupling between microwave resonances and YIG magnons: hybrid modes, energy exchange and open systems.",
  },
  researchKicker: { "zh-TW": "研究方向", en: "Research directions" },
  researchMore: { "zh-TW": "看研究領域", en: "Explore research areas" },
  aboutMore: { "zh-TW": "認識 QEL", en: "Meet QEL" },
  revealTitle: [
    { "zh-TW": "從微波", en: "From microwaves" },
    { "zh-TW": "探索量子", en: "to quantum" },
  ],
  revealHint: {
    "zh-TW": "往下滑：粒子圍成光圈打開實驗裝置，再逐一看儀器",
    en: "Scroll: the light ring opens onto the apparatus, then visits each instrument",
  },
  ctaTitle: [
    { "zh-TW": "走進", en: "Step into" },
    { "zh-TW": "實驗室。", en: "the lab." },
  ],
  ctaButton: { "zh-TW": "開始導覽", en: "Start the tour" },
  scroll: { "zh-TW": "往下滑", en: "Scroll" },
  pagerHint: {
    "zh-TW": "滾輪、方向鍵或點按換頁",
    en: "Wheel, arrow keys or tap to change slides",
  },
  pagerPrev: { "zh-TW": "上一頁", en: "Previous slide" },
  pagerNext: { "zh-TW": "下一頁", en: "Next slide" },
  pagerLabel: { "zh-TW": "首頁換頁", en: "Home slides" },
  pagerSections: [
    { "zh-TW": "首頁", en: "Home" },
    { "zh-TW": "01 微波", en: "01 Microwave" },
    { "zh-TW": "02 研究方向", en: "02 Research" },
    { "zh-TW": "實驗裝置", en: "Apparatus" },
    { "zh-TW": "聯絡", en: "Contact" },
  ],
} satisfies Record<string, Text | Text[]>;

/** One plain-language line per lab research area (from the Research page copy). */
export const researchLines: Record<TopicId, Text> = {
  hermitian: {
    "zh-TW": "封閉系統的基準，研究模態之間的相干交互作用。",
    en: "The closed-system baseline for coherent interaction between modes.",
  },
  nonhermitian: {
    "zh-TW": "有損耗、會與環境交換能量的開放系統。",
    en: "Open systems with loss that exchange energy with their environment.",
  },
  ep: {
    "zh-TW": "本徵值與本徵向量同時合併的特殊退化。",
    en: "Degeneracies where eigenvalues and eigenvectors coalesce together.",
  },
  cpa: {
    "zh-TW": "靠入射波的相干干涉，讓總散射輸出降到零。",
    en: "Coherent interference of incoming waves drives total scattered output to zero.",
  },
  magnonics: {
    "zh-TW": "微波共振與 YIG 磁振子的相干耦合。",
    en: "Coherent coupling of microwave resonances and YIG magnons.",
  },
  giant: {
    "zh-TW": "同一模態在多處耦合波導，傳播相位帶來干涉。",
    en: "One mode couples to a waveguide at several points; propagation phases interfere.",
  },
};

/** Camera stops over the dark apparatus render (fractions of the image). */
export const tourStops: {
  id: string;
  fx: number;
  fy: number;
  s: number;
  label?: Text;
  note?: Text;
}[] = [
  { id: "all", fx: 0.5, fy: 0.5, s: 1 },
  {
    id: "desk",
    fx: 0.32,
    fy: 0.5,
    s: 2.1,
    label: { "zh-TW": "電腦工作站", en: "Workstation" },
    note: { "zh-TW": "量測軟體與數據", en: "Measurement software and data" },
  },
  {
    id: "rack",
    fx: 0.507,
    fy: 0.47,
    s: 2.3,
    label: { "zh-TW": "向量網路分析儀", en: "Vector network analyzer" },
    note: {
      "zh-TW": "R&S ZNA，量測微波響應",
      en: "R&S ZNA, microwave response",
    },
  },
  {
    id: "magnet",
    fx: 0.6,
    fy: 0.43,
    s: 2.4,
    label: { "zh-TW": "電磁鐵與樣品台", en: "Electromagnet and sample stage" },
    note: {
      "zh-TW": "樣品置於兩極之間",
      en: "The sample sits between the poles",
    },
  },
  {
    id: "ctrl",
    fx: 0.762,
    fy: 0.53,
    s: 2.2,
    label: { "zh-TW": "量子控制器", en: "Quantum controller" },
    note: {
      "zh-TW": "Zurich Instruments SHFQC",
      en: "Zurich Instruments SHFQC",
    },
  },
  { id: "end", fx: 0.55, fy: 0.5, s: 1.15 },
];
