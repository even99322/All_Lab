export type TopicId =
  "hermitian" | "nonhermitian" | "ep" | "cpa" | "magnonics" | "giant";
export type TopicCopy = Readonly<{
  name: string;
  summary: string;
  what: string;
  why: string;
  idea: string;
  caution: string;
}>;
export type ResearchTopic = Readonly<{
  id: TopicId;
  en: TopicCopy;
  "zh-TW": TopicCopy;
  formula: string;
  reference: { title: string; url: string };
}>;
export const researchTopics: readonly ResearchTopic[] = [
  {
    id: "hermitian",
    formula: "H† = H; U†U = I",
    reference: {
      title:
        "Novotny — Strong coupling, energy splitting, and level crossings: A classical perspective (2010)",
      url: "https://doi.org/10.1119/1.3471177",
    },
    "zh-TW": {
      name: "厄米系統",
      summary:
        "厄米系統是理解量子力學與波動耦合的重要基礎。其哈密頓量具有實數本徵值，封閉系統中的時間演化保持機率守恆，可用來研究能階結構與不同模態之間的相干交互作用。",
      what: "以厄米哈密頓量描述的理想封閉系統，具有實數能量本徵值；其么正演化保持態的範數。",
      why: "它提供比較開放系統的基準，也幫助理解兩個模態如何相干地交換激發。",
      idea: "相干耦合可讓原本接近的能階出現排斥，形成不同組合的混合模態。",
      caution: "並非所有厄米系統都沒有簡併；能階排斥與其耦合及對稱性有關。",
    },
    en: {
      name: "Hermitian Systems",
      summary:
        "Hermitian systems provide a foundation for quantum mechanics and coupled waves. Their Hamiltonians have real eigenvalues, while unitary evolution in a closed system preserves probability. They offer a clear setting for understanding energy levels, coherent interactions and the exchange of excitations between modes.",
      what: "An ideal closed system described by a Hermitian Hamiltonian has real energy eigenvalues and norm-preserving unitary evolution.",
      why: "It provides a reference for open systems and explains coherent exchange between modes.",
      idea: "Coherent coupling can produce level repulsion and hybrid modes with different superpositions.",
      caution:
        "Hermitian systems can have degeneracies; level repulsion depends on coupling and symmetry.",
    },
  },
  {
    id: "nonhermitian",
    formula: "Heff = H₀ − iΓ/2; Γ ⪰ 0 (passive)",
    reference: {
      title: "El-Ganainy et al. — Non-Hermitian physics and PT symmetry (2018)",
      url: "https://doi.org/10.1038/nphys4323",
    },
    "zh-TW": {
      name: "非厄米系統",
      summary:
        "非厄米物理研究開放系統中的損耗、能量交換與特殊模態行為。透過有效非厄米模型，可以描述具有複數本徵頻率的共振系統，並探索一般封閉系統中不易出現的特殊現象。",
      what: "當系統與環境交換能量，有效非厄米哈密頓量可描述共振模態的頻率與衰減。",
      why: "微波與磁振子的真實共振都會有損耗，開放系統模型讓這些效應成為可分析的物理。",
      idea: "在 exp(−iωt) 慣例下，被動衰減模態的本徵頻率虛部為非正值。",
      caution: "非厄米不必然代表增益；僅含被動損耗的系統也可以是非厄米系統。",
    },
    en: {
      name: "Non-Hermitian Physics",
      summary:
        "Non-Hermitian physics describes open systems with loss, exchange with an environment and distinctive mode behavior. Effective models use complex eigenfrequencies to capture both oscillation and decay, revealing effects that do not arise in the same way in an ideal closed system.",
      what: "An effective non-Hermitian Hamiltonian describes resonance frequencies and decay when a system exchanges energy with its environment.",
      why: "Real microwave and magnon resonances have losses. Open-system models make those losses part of the physics.",
      idea: "With exp(−iωt), a passively decaying eigenmode has a nonpositive imaginary eigenfrequency.",
      caution:
        "Non-Hermitian does not require gain. A purely passive lossy system can be non-Hermitian.",
    },
  },
  {
    id: "ep",
    formula: "Eigenvalues + eigenvectors coalesce",
    reference: {
      title: "Miri & Alù — Exceptional points in optics and photonics (2019)",
      url: "https://doi.org/10.1126/science.aar7709",
    },
    "zh-TW": {
      name: "例外點",
      summary:
        "例外點是非厄米系統中的特殊退化條件，此時兩個或多個本徵值及對應本徵向量同時合併。這種現象會改變系統的模態結構與參數響應，是非厄米波動物理的重要研究方向。",
      what: "例外點是算符的缺陷簡併：本徵值與對應本徵向量同時合併，獨立本徵向量的數目減少。",
      why: "模態結構的改變會影響參數響應與動態，讓它成為研究開放波動系統的重要概念。",
      idea: "一般厄米簡併仍可選出完整正交本徵基底；例外點則不行。",
      caution: "頻譜交叉、反交叉或反射零點，都不足以單獨判定例外點。",
    },
    en: {
      name: "Exceptional Points",
      summary:
        "Exceptional points are special non-Hermitian degeneracies at which eigenvalues and their eigenvectors coalesce. The resulting change in mode structure alters how a system responds to parameters and evolves in time, making these points an important topic in open wave physics.",
      what: "An exceptional point is a defective degeneracy: eigenvalues and eigenvectors coalesce, reducing the number of independent eigenvectors.",
      why: "The changed mode structure affects response and dynamics in open wave systems.",
      idea: "An ordinary Hermitian degeneracy admits a complete orthogonal eigenbasis; an exceptional point does not.",
      caution:
        "A spectral crossing, avoided crossing or reflection zero alone does not establish an exceptional point.",
    },
  },
  {
    id: "cpa",
    formula: "b = S a = 0; a ≠ 0",
    reference: {
      title: "Chong et al. — Coherent Perfect Absorbers (2010)",
      url: "https://doi.org/10.1103/PhysRevLett.105.053901",
    },
    "zh-TW": {
      name: "相干完美吸收",
      summary:
        "相干完美吸收利用多個入射波之間的相干干涉，配合適當的共振與損耗條件，使系統的總輸出散射功率降至零。它展示了如何透過入射波的相位與振幅控制能量吸收。",
      what: "在合適的頻率、入射振幅、相位與耗散匹配下，非零的相干入射可對應到零總散射輸出。",
      why: "它說明吸收不只由材料決定，也可以由入射波的相干條件調控。",
      idea: "雙向入射的輸出先以複數振幅相加，再計算各開放通道的總功率。",
      caution: "能量透過耗散流向環境，並非永久留在共振器；零反射也不等於 CPA。",
    },
    en: {
      name: "Coherent Perfect Absorption",
      summary:
        "Coherent perfect absorption combines interference between incident waves with suitable resonance and loss conditions, reducing the total outgoing scattered power to zero. It demonstrates how the phases and amplitudes of coherent inputs can control absorption, rather than treating absorption as a material property alone.",
      what: "At matched frequency, input amplitudes, relative phase and loss, a nonzero coherent input can yield zero total scattered output.",
      why: "Absorption can be controlled through coherent illumination as well as material properties.",
      idea: "Add complex amplitudes first, then count the output power in every open channel.",
      caution:
        "Energy is dissipated into the environment, not stored forever. Zero reflection alone is not CPA.",
    },
  },
  {
    id: "magnonics",
    formula: "Microwave mode ↔ collective magnon mode",
    reference: {
      title: "Rameshti et al. — Cavity magnonics (2022)",
      url: "https://doi.org/10.1016/j.physrep.2022.06.001",
    },
    "zh-TW": {
      name: "腔體磁振子學",
      summary:
        "腔體磁振子學研究微波共振模態與磁性材料中集體自旋激發的交互作用。透過光子與磁振子的相干耦合，可以觀察混合模態、能量交換及多種可調控的波動現象。",
      what: "磁振子是磁性材料中集體自旋激發的描述；YIG 可提供與微波模態交互作用的磁振子共振。",
      why: "將磁性共振與微波共振結合，提供研究可調混合模態與相干能量交換的平台。",
      idea: "足夠的相干耦合可使兩種模態混合；是否能分辨量測峰值仍與線寬及量測通道有關。",
      caution:
        "概念性模態圖不代表原子自旋的空間軌跡，也不表示已控制單一磁振子量子態。",
    },
    en: {
      name: "Cavity Magnonics",
      summary:
        "Cavity magnonics studies interactions between microwave resonances and collective spin excitations in magnetic materials such as YIG. Coherent photon–magnon coupling produces hybrid modes and excitation exchange, providing a tunable platform for investigating wave behavior across magnetic and electromagnetic systems.",
      what: "Magnons describe collective spin excitations. YIG supports magnetic resonances that can interact with microwave modes.",
      why: "Combining magnetic and microwave resonances provides a platform for tunable hybrid modes and coherent exchange.",
      idea: "Coherent coupling can hybridize the modes. Resolving measured peaks also depends on linewidths and measurement channels.",
      caution:
        "Mode drawings are not atomic spin trajectories and do not imply control of a single-magnon quantum state.",
    },
  },
  {
    id: "giant",
    formula: "F = Σp cp exp(ikxp); κ ∝ |F|²",
    reference: {
      title:
        "Kockum et al. — Designing frequency-dependent relaxation rates and Lamb shift for a giant artificial atom (2014)",
      url: "https://doi.org/10.1103/PhysRevA.90.013837",
    },
    "zh-TW": {
      name: "多點耦合系統",
      summary:
        "多點耦合系統讓單一有效模態在不同空間位置與波導交互作用。不同耦合位置之間的傳播相位會產生干涉，進而改變有效耦合與輻射耗散行為。",
      what: "同一個有效模態在多個空間位置耦合到波導，讓各位置的輻射振幅帶有不同傳播相位。",
      why: "位置與相位提供調控輻射衰減的新方式，也是 Giant Spin Ensemble 相關研究的基礎。",
      idea: "在適用的 Markov 近似下，耦合振幅的相量和可形成建設性或破壞性干涉；延遲太大時需更完整模型。",
      caution:
        "三個耦合點不是三個獨立磁振子；三點干涉增強不直接等於多體超輻射。",
    },
    en: {
      name: "Giant Coupling Systems",
      summary:
        "Multi-point coupling lets a single effective mode interact with a waveguide at different spatial positions. Propagation phases between the coupling points produce constructive or destructive interference, changing effective radiative coupling and decay. This is a foundation for research on giant spin ensembles.",
      what: "One effective mode couples to a waveguide at several positions, with a propagation phase associated with each radiative amplitude.",
      why: "Position and phase become tools for controlling radiative decay and studying giant spin ensembles.",
      idea: "In an appropriate Markov limit, the phasor sum gives constructive or destructive interference. Long delays require a more complete model.",
      caution:
        "Three coupling points are not three independent magnons. Interference enhancement is not by itself many-body superradiance.",
    },
  },
];
export const researchOverview = {
  en: "We explore how microwave waves and collective magnetic excitations interact, exchange energy and respond to loss. These six concepts introduce the physics; they are content categories, not a claim of six separate experimental results.",
  "zh-TW":
    "我們探索微波與集體磁性激發如何交互作用、交換能量，以及回應損耗。以下六個概念是研究內容的分類介紹，不代表六項已完成的獨立實驗成果。",
};
