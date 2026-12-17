import type { TopicId } from "./content";
/** Short index introductions. Full approved copy stays in each concept note. */
export const researchIndexIntros: Record<
  TopicId,
  Record<"en" | "zh-TW", string>
> = {
  hermitian: {
    en: "Closed-system dynamics, real eigenvalues and coherent exchange between coupled modes.",
    "zh-TW": "從實數本徵值與守恆演化，理解封閉系統中的相干耦合與模態交換。",
  },
  nonhermitian: {
    en: "Complex eigenfrequencies and dissipation in systems that exchange energy with an environment.",
    "zh-TW": "以複數本徵頻率描述開放系統，探索損耗、環境與模態響應的關係。",
  },
  ep: {
    en: "Where eigenvalues and eigenvectors coalesce, changing the response of an open system.",
    "zh-TW": "本徵值與本徵向量同時合併的特殊條件，以及隨之改變的系統響應。",
  },
  cpa: {
    en: "How matched coherent inputs and dissipation can eliminate all outgoing scattered waves.",
    "zh-TW": "透過入射波的相位、振幅與耗散匹配，理解總散射輸出為零的條件。",
  },
  magnonics: {
    en: "Coupled microwave and collective spin excitations, hybrid modes and coherent exchange.",
    "zh-TW": "結合微波共振與集體自旋激發，研究混合模態與相干能量交換。",
  },
  giant: {
    en: "How propagation phase links several coupling points of one effective mode.",
    "zh-TW": "讓同一模態在多個位置與波導耦合，觀察傳播相位帶來的干涉。",
  },
};
