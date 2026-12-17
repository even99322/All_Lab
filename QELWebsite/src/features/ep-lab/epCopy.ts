// Bilingual teaching copy and TeX for the EP topic. Every formula here is the
// one the solver in physics/models/ep/model.ts evaluates (energy-rate form).
type Copy = readonly [en: string, zh: string];

export type EpStep = Readonly<{
  id: string;
  /** Coupling in units of γm/2 (the EP sits at 1). */
  gOverEp: number;
  title: Copy;
  body: Copy;
  tex: readonly string[];
  note?: Copy;
}>;

export const EP_STEPS: readonly EpStep[] = [
  {
    id: "weak",
    gOverEp: 0.55,
    title: [
      "Weak coupling: no perfect absorption yet",
      "弱耦合：還沒有完美吸收",
    ],
    body: [
      "Microwave photons enter from both ports in phase and drive the cavity photon (a), which hands energy to the YIG magnon (b). With weak coupling the magnon cannot take up enough energy, so some power always leaks back out of both ports.",
      "微波光子從兩個埠同相射入，驅動腔光子 a，再把能量交給 YIG 磁振子 b。耦合太弱時磁振子吸收不夠，兩邊出口一直有功率漏出。",
    ],
    tex: [
      String.raw`\begin{aligned}\dot a ={}& -i\omega_c a-\tfrac{\kappa_1+\kappa_2+\kappa_{\rm int}}{2}a-i g\,b\\ &+\sqrt{\kappa_1}\,s_1^{+}+\sqrt{\kappa_2}\,s_2^{+}\end{aligned}`,
      String.raw`\dot b = -i\omega_m b-\tfrac{\gamma_m}{2}\,b-i g\,a`,
      String.raw`s_j^{-}=-s_j^{+}+\sqrt{\kappa_j}\,a`,
    ],
  },
  {
    id: "approach",
    gOverEp: 0.85,
    title: ["Stronger coupling: the leak shrinks", "耦合變強：漏光越來越少"],
    body: [
      "Setting both outputs to zero turns the matched inputs into an effective gain Γ on the cavity. Perfect-absorption frequencies are the eigenvalues of this effective PT-symmetric Hamiltonian. Below the EP they are a complex pair, so no real frequency is perfectly absorbed, but the leak shrinks as g grows.",
      "令兩個輸出為零，匹配輸入等效成腔上的增益 Γ。完美吸收頻率就是這個等效 PT 對稱哈密頓量的本徵值。在例外點之前它們是一對複數，沒有實數頻率能完美吸收；但 g 越大，漏光越少。",
    ],
    tex: [
      String.raw`H_{\rm CPA}=\begin{pmatrix}\omega_c+i\Gamma & g\\ g & \omega_m-i\gamma_m/2\end{pmatrix}`,
      String.raw`\Gamma=\tfrac{\kappa_1+\kappa_2-\kappa_{\rm int}}{2}`,
      String.raw`\text{PT balance: }\Gamma=\tfrac{\gamma_m}{2},\ \ \omega_c=\omega_m=\omega_0`,
      String.raw`\omega_{1,2}=\omega_0\pm\sqrt{g^{2}-(\gamma_m/2)^{2}}`,
      String.raw`g<\tfrac{\gamma_m}{2}:\ \ \omega_{1,2}=\omega_0\pm i\sqrt{(\gamma_m/2)^{2}-g^{2}}\ \notin\mathbb R`,
    ],
    note: [
      "Input must be matched: in phase with |s₂⁺/s₁⁺| = √(κ₂/κ₁).",
      "輸入須匹配：同相且 |s₂⁺/s₁⁺| = √(κ₂/κ₁)。",
    ],
  },
  {
    id: "ep",
    gOverEp: 1,
    title: ["The exceptional point: g = γm/2", "例外點：g = γm/2"],
    body: [
      "The two eigenvalues AND their eigenvectors of H_CPA merge onto the real axis. Exactly one frequency is perfectly absorbed and both exits go dark; the absorption line is unusually flat: the leaked power grows as δ⁴ instead of δ². The photons are absorbed by the losses, not trapped.",
      "H_CPA 的兩個本徵值與本徵向量同時合併並落到實軸上，剛好出現一個完美吸收頻率，兩邊出口全暗。吸收線形異常平坦：漏出功率隨 δ⁴ 增加，而不是 δ²。光子是被損耗吸收，不是被困住。",
    ],
    tex: [
      String.raw`g_{\rm EP}=\tfrac{\gamma_m}{2}\ \ \text{(energy rates)}`,
      String.raw`\text{Zhang 2017: } g_m=\gamma_m\ \text{(amplitude rates)}`,
      String.raw`\text{CPA-EP: } P_{\rm out}(\omega_0+\delta)\propto \delta^{4}`,
      String.raw`\text{ordinary CPA: } P_{\rm out}\propto\delta^{2}`,
    ],
  },
  {
    id: "strong",
    gOverEp: 2,
    title: [
      "Past the EP: two perfect-absorption frequencies",
      "越過例外點：分裂成兩個完美吸收頻率",
    ],
    body: [
      "Above the EP the eigenvalues are real and split apart. Driving at either one, energy first swings between photon and magnon, then both outgoing waves cancel and both exits go dark.",
      "超過例外點後本徵值是實數並分裂成兩個。驅動在其中任一個頻率，能量先在光子與磁振子之間來回擺盪，之後兩個出射波互相抵消，兩邊出口全暗。",
    ],
    tex: [
      String.raw`g>\tfrac{\gamma_m}{2}:\ \ \omega_{1,2}=\omega_0\pm\sqrt{g^{2}-(\gamma_m/2)^{2}}\ \in\mathbb R`,
    ],
  },
];

export const EP_SYMBOLS: readonly (readonly [string, Copy, string])[] = [
  [
    String.raw`a,\ b`,
    [
      "Cavity-photon and magnon (Kittel) mode amplitudes",
      "腔光子與磁振子（Kittel）模態振幅",
    ],
    "√J",
  ],
  [
    String.raw`s_j^{\pm}`,
    ["Incoming / outgoing wave at port j", "埠 j 的入射／出射波"],
    "√W",
  ],
  [
    String.raw`\omega_c,\ \omega_m`,
    ["Cavity and magnon angular frequencies", "腔與磁振子角頻率"],
    "rad/s",
  ],
  [
    String.raw`\kappa_1,\ \kappa_2`,
    ["Port energy decay rates", "埠的能量衰減率"],
    "rad/s",
  ],
  [
    String.raw`\kappa_{\rm int},\ \gamma_m`,
    [
      "Intrinsic cavity and magnon energy decay rates",
      "腔與磁振子的內稟能量衰減率",
    ],
    "rad/s",
  ],
  [
    String.raw`g`,
    ["Cavity–magnon amplitude coupling", "腔–磁振子振幅耦合"],
    "rad/s",
  ],
  [
    String.raw`\Gamma`,
    ["Effective gain supplied by the matched inputs", "匹配輸入提供的等效增益"],
    "rad/s",
  ],
];

export const EP_ASSUMPTIONS: readonly Copy[] = [
  [
    "Linear, single cavity mode and single magnon (Kittel) mode, rotating-wave and Markovian ports; time convention exp(−iωt).",
    "線性；單一腔模與單一磁振子（Kittel）模；旋轉波近似與馬可夫埠；時間慣例 exp(−iωt)。",
  ],
  [
    "κ and γ are energy decay rates; amplitudes decay at half the rate. Zhang et al. quote amplitude rates, so their gm = γm is g = γm/2 here.",
    "κ、γ 為能量衰減率，振幅以一半速率衰減。Zhang 等人使用振幅率，所以文中的 gm = γm 在此寫成 g = γm/2。",
  ],
  [
    "Direct two-port cavity with no through path. Real-axis CPA needs the matched input and PT balance κ₁+κ₂−κint = γm.",
    "兩埠直接耦合腔，沒有旁通路徑。要在實頻率上出現 CPA，需要匹配輸入與 PT 平衡 κ₁+κ₂−κint = γm。",
  ],
  [
    "Teaching model, not calibrated QEL hardware. The 5 GHz centre frequency is illustrative; only the EP-01 preset uses measured rates.",
    "教學模型，不是 QEL 實際裝置的校正。中心頻率 5 GHz 為示意；只有 EP-01 預設使用論文量測的衰減率。",
  ],
];

export const EP_MISCONCEPTIONS: readonly Copy[] = [
  [
    "An EP does not trap photons. Here they are absorbed by κint and γm. Trapping belongs to bound states (see Bandgap).",
    "EP 不會困住光子；這裡光子是被 κint 與 γm 吸收。困住光子屬於束縛態（見 Bandgap）。",
  ],
  [
    "This EP lives in the S-matrix ZEROS (H_CPA). The passive POLES (H with −i(κ₁+κ₂+κint)/2) have their own, different EP.",
    "這個 EP 在 S 矩陣的「零點」（H_CPA）上；被動系統的「極點」（腔上為 −i(κ₁+κ₂+κint)/2）有另一個不同位置的 EP。",
  ],
  [
    "A deep dip or two crossing lines alone do not prove an EP; check eigenvector coalescence and compare with an off-EP control.",
    "單一深凹陷或兩條線交會不足以證明 EP；要確認本徵向量合併，並和離開 EP 的對照組比較。",
  ],
];

export const EP_REFERENCES: readonly (readonly [string, string, Copy])[] = [
  [
    "EP-01",
    "https://doi.org/10.1038/s41467-017-01634-w",
    [
      "Zhang et al., Nat. Commun. 8, 1368 (2017), Eq. (1)–(3), Fig. 3 — CPA exceptional point in cavity magnon-polaritons",
      "Zhang 等，Nat. Commun. 8, 1368 (2017)，式 (1)–(3)、圖 3：腔磁振子極化子的 CPA 例外點",
    ],
  ],
  [
    "EP-02",
    "https://doi.org/10.1103/PhysRevLett.122.093901",
    [
      "Sweeney et al., PRL 122, 093901 (2019) — perfectly absorbing EPs, quartic line shape (equation numbers not checked)",
      "Sweeney 等，PRL 122, 093901 (2019)：完美吸收 EP 與四次方線形（式號未核對）",
    ],
  ],
  [
    "EP-05",
    "https://doi.org/10.1126/science.abj1028",
    [
      "Wang et al., Science 373, 1261 (2021) — CPA at an EP observed optically (equation numbers not checked)",
      "Wang 等，Science 373, 1261 (2021)：光學 CPA-EP 實驗（式號未核對）",
    ],
  ],
  [
    "TC-01",
    "https://doi.org/10.1364/JOSAA.20.000569",
    [
      "Fan, Suh & Joannopoulos, JOSA A 20, 569 (2003) — temporal coupled-mode theory (equation numbers not checked)",
      "Fan、Suh、Joannopoulos，JOSA A 20, 569 (2003)：時域耦合模理論（式號未核對）",
    ],
  ],
];
