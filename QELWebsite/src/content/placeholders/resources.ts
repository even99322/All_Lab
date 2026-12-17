import type { PublicResource } from "../schema/resource";

/** User-announced standalone tools. URLs stay absent until provided by the owner. */
export const publicResources: readonly PublicResource[] = [
  {
    id: "log-browser",
    subtitle: {
      "zh-TW": "科學資料視覺化",
      en: "Scientific Data Visualization",
    },
    title: { "zh-TW": "Log Browser", en: "Log Browser" },
    description: {
      "zh-TW":
        "獨立瀏覽科學紀錄與資料，以視覺化探索內容。支援格式以專案 README 為準。",
      en: "Explore scientific logs and data through visualization. See the README for supported formats.",
    },
    category: "software",
    type: "link",
    fileFormat: "Source code",
    tags: [{ "zh-TW": "紀錄 瀏覽 日誌", en: "logs browser viewer" }],
    visibility: "public",
    state: "verified",
    visible: true,
  },
  {
    id: "analysis-software",
    subtitle: { "zh-TW": "科學資料處理", en: "Scientific Data Processing" },
    title: { "zh-TW": "Analysis Software", en: "Analysis Software" },
    description: {
      "zh-TW":
        "用於科學資料處理的獨立分析工具，實際功能與支援格式以專案說明為準。",
      en: "An independent tool for scientific data processing. See the repository for supported workflows.",
    },
    category: "software",
    type: "link",
    fileFormat: "Source code",
    tags: [{ "zh-TW": "分析 數據 資料", en: "analysis data" }],
    visibility: "public",
    state: "verified",
    visible: true,
  },
  {
    id: "latex-software",
    subtitle: { "zh-TW": "科學寫作", en: "Scientific Writing" },
    title: { "zh-TW": "LaTeX Editor", en: "LaTeX Editor" },
    description: {
      "zh-TW":
        "以 LaTeX 進行科學寫作的獨立編輯工具，安裝環境與功能以專案 README 為準。",
      en: "Write with LaTeX in an independent editor. Setup and features are described in the README.",
    },
    category: "software",
    type: "link",
    fileFormat: "Source code",
    tags: [{ "zh-TW": "LaTeX 排版 論文", en: "LaTeX typesetting writing" }],
    visibility: "public",
    state: "verified",
    visible: true,
  },
];
