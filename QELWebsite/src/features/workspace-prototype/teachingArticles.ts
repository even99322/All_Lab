import type { DocumentNode } from "./types";
import { paragraph } from "./content";

/** Short teaching notes for the demo knowledge base. Not author-reviewed articles. */
const h2 = (text: string): DocumentNode => ({
  type: "heading",
  attrs: { level: 2 },
  content: [{ type: "text", text }],
});
const math = (latex: string): DocumentNode => ({
  type: "blockMath",
  attrs: { latex },
});
const list = (items: string[], ordered = false): DocumentNode => ({
  type: ordered ? "orderedList" : "bulletList",
  content: items.map((text) => ({
    type: "listItem",
    content: [paragraph(text)],
  })),
});

export type TeachingArticle = {
  title: string;
  subtitle: string;
  labScene: string;
  references: string[];
  body: DocumentNode[];
};

const NOTE =
  "教學整理，尚未經實驗室審閱；正式內容請由作者撰寫並審閱。 / Teaching notes, not yet reviewed by the lab.";

export const teachingArticles: Record<string, TeachingArticle> = {
  "non-hermitian": {
    title: "Introduction to Non-Hermitian Physics",
    subtitle: "教學整理 · 開放系統、複數頻率與例外點（EP）",
    labScene: "ep",
    references: [
      "https://doi.org/10.1126/science.aar7709",
      "https://doi.org/10.1088/1751-8113/45/44/444016",
    ],
    body: [
      h2("開放系統與複數頻率"),
      paragraph(
        "會和外界交換能量的系統（例如會漏光的共振腔、有阻尼的磁振子），有效哈密頓量不再是厄米的，本徵頻率變成複數：實部是共振頻率，虛部是衰減率。本站一律採用時間相依 exp(−iωt)；γ、κ 為能量衰減率，振幅以一半的速率衰減。",
      ),
      math("a(t)=a(0)\\,e^{-i\\omega t-\\gamma t/2}"),
      h2("兩模態模型"),
      paragraph(
        "兩個模態（頻率 ω₁、ω₂，損耗 γ₁、γ₂）以強度 g 耦合，有效哈密頓量與本徵值為：",
      ),
      math(
        "H=\\begin{pmatrix}\\omega_1-i\\gamma_1/2 & g\\\\ g & \\omega_2-i\\gamma_2/2\\end{pmatrix}",
      ),
      math(
        "\\omega_\\pm=\\bar\\omega-\\frac{i\\bar\\gamma}{2}\\pm\\sqrt{g^2+\\left(\\frac{\\Delta}{2}-\\frac{i\\delta}{4}\\right)^2}",
      ),
      math(
        "\\bar\\omega=\\tfrac{\\omega_1+\\omega_2}{2},\\ \\bar\\gamma=\\tfrac{\\gamma_1+\\gamma_2}{2},\\ \\Delta=\\omega_1-\\omega_2,\\ \\delta=\\gamma_1-\\gamma_2",
      ),
      h2("例外點（Exceptional Point, EP）"),
      paragraph(
        "平方根內為零時，兩個本徵值與兩個本徵向量同時合併，這個點稱為例外點。兩模態頻率相同（Δ = 0）時，條件是 g = |γ₁ − γ₂| / 4。",
      ),
      list([
        "g 小於 |γ₁ − γ₂|/4：兩模態頻率相同、損耗不同（弱耦合側）。",
        "g 大於 |γ₁ − γ₂|/4：頻率分裂、損耗相同（強耦合側）。",
        "EP 和一般的簡併不同：本徵向量也合併，因此對微擾特別敏感，分裂量與微擾大小的平方根成正比。",
      ]),
      h2("動手看看"),
      paragraph(
        "在互動實驗室的 EP 主題中，耦合由弱到強逐步增加，可以看到兩條本徵頻率在 EP 合併後再分開。",
      ),
      paragraph(NOTE),
    ],
  },
  "yig-cavity": {
    title: "YIG / Cavity Magnonics",
    subtitle: "教學整理 · Kittel 模、相干耦合 J 與耗散耦合 Γ",
    labScene: "yig",
    references: [
      "https://doi.org/10.1103/PhysRevLett.121.137203",
      "https://doi.org/10.1103/PhysRevLett.113.083603",
    ],
    body: [
      h2("YIG 與磁振子"),
      paragraph(
        "YIG（釔鐵石榴石）是阻尼極低的鐵磁絕緣體。外加磁場 H₀ 讓磁化沿場方向排列，微波可以激發所有自旋一起進動的均勻模（Kittel 模），它的量子就是磁振子。對球形樣品、忽略異向性時，頻率隨磁場線性變化：",
      ),
      math(
        "f_m=\\frac{\\gamma_e}{2\\pi}\\,\\mu_0H_0,\\qquad \\frac{\\gamma_e}{2\\pi}\\approx 28\\ \\mathrm{GHz/T}",
      ),
      paragraph(
        "實際 YIG 的 Gilbert 阻尼約 3×10⁻⁵～10⁻⁴。注意：下方耦合模型中的 α 是磁振子的內部損耗率，和 Gilbert 阻尼常數是不同的量。",
      ),
      h2("光子與磁振子的耦合模型"),
      math(
        "\\hat H/\\hbar=\\tilde\\omega_c\\hat a^\\dagger\\hat a+\\tilde\\omega_m\\hat m^\\dagger\\hat m+(J-i\\Gamma)(\\hat a^\\dagger\\hat m+\\hat m^\\dagger\\hat a)",
      ),
      list([
        "ω̃c = ωc − i(β + κ)、ω̃m = ωm − i(α + γ)：同時含內部損耗 β、α 與外部損耗 κ、γ 的複數頻率。",
        "J：光子與磁振子之間直接的相干耦合。",
        "κ、γ：兩個模態各自漏到同一條行波的外部損耗；同一條行波也產生耗散耦合 Γ = √κγ。外部損耗必須同時放進對角項，系統才保持被動。",
      ]),
      h2("能級互斥與能級相吸"),
      paragraph(
        "掃描磁場讓 ωm 經過 ωc：J 主導時兩條本徵頻率互相推開（anticrossing，能級互斥）；Γ 主導時兩條頻率在一段範圍內靠攏、線寬分開（能級相吸）。J 與 Γ 的相對大小決定是哪一種。",
      ),
      h2("量測提示"),
      list([
        "用 VNA 量 S21 或 S11，對磁場掃描得到頻率–磁場色圖。",
        "擬合前先寫清楚時間慣例，以及 κ、γ 是能量還是振幅衰減率。",
      ]),
      paragraph(NOTE),
    ],
  },
  "vna-sop": {
    title: "VNA Calibration SOP",
    subtitle: "教學整理 · S 參數與校正觀念（非實驗室核准 SOP）",
    labScene: "",
    references: [
      "https://scdn.rohde-schwarz.com/ur/pws/dl_downloads/pdm/cl_manuals/getting_started/1178_6456_01/ZNA_GettingStarted_en_27.pdf",
      "https://www.rohde-schwarz.com/us/manual/rs-zna-user-manual_78701-601863.html",
    ],
    body: [
      h2("VNA 量什麼"),
      paragraph(
        "向量網路分析儀（VNA）送出已知的微波，同時量反射和穿透的幅度與相位，用 S 參數表示。S_ij 是「從埠 j 送入、在埠 i 量到」的波比：",
      ),
      math("S_{ij}=\\left.\\frac{b_i}{a_j}\\right|_{a_k=0,\\;k\\neq j}"),
      list([
        "S11：埠 1 的反射，看輸入端匹配好不好。",
        "S21：從埠 1 到埠 2 的穿透，看損耗與相位。",
        "dB 值為 20 log₁₀|S|；群延遲 τg = −dφ/dω。",
      ]),
      h2("為什麼要校正"),
      paragraph(
        "纜線、轉接頭和儀器內部都會帶來損耗、相位延遲與反射，沒校正時量到的是「待測物＋整條路徑」。校正是用已知的標準件量出系統誤差，再把量測參考面移到待測物的接點。兩埠量測常用 12 項誤差模型：每個方向各有方向性、源匹配、反射追蹤、負載匹配、穿透追蹤與隔離。",
      ),
      h2("常見校正方式"),
      list([
        "OSM（單埠）：Open、Short、Match 三個標準件。",
        "TOSM／SOLT（兩埠）：兩個埠各接 Open、Short、Match，再接一次 Through，共 7 次量測。",
        "TRL：Through、Reflect、Line，適合不容易使用同軸標準件的平面電路；Line 只在一段頻寬內有效。",
      ]),
      h2("一般流程（教學用）"),
      list(
        [
          "先預熱儀器，設定頻率範圍、點數、IF 頻寬與輸出功率。校正後再改這些設定，校正就會失效。",
          "確認校正套件型號和接頭種類，檢查接頭是否乾淨、用扭力扳手鎖緊。",
          "在要量測的參考面，依序接上每個標準件並量測。",
          "套用校正，接 Through 驗證：|S21| 應接近 0 dB，S11 應很低。",
          "儲存校正檔，記錄日期、校正套件與設定。",
        ],
        true,
      ),
      paragraph(
        "本文依 R&S ZNA 使用手冊的一般概念整理；實際操作以實驗室核准的 SOP 與儀器手冊為準。可以先在「儀器操作模擬」的 VNA 頁面練習校正畫面。",
      ),
      paragraph(NOTE),
    ],
  },
};
