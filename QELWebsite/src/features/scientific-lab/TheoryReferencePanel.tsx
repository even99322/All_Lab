import type { Copy, SceneId } from "./config";
import type { Snapshot } from "./snapshot";
const theory: Record<
  SceneId,
  {
    equations: string[];
    references: { title: string; url: string }[];
    description: Copy;
  }
> = {
  waveguide: {
    description: [
      "Passive scalar TEM network. Propagation, scatterers and boundary feedback are solved coherently.",
      "被動純量 TEM 網路；傳播、散射中心與邊界回授以複數振幅求解。",
    ],
    equations: [
      "z = exp(+iωL/v); b = S a",
      "S11 = r = −(κe/2)/[(κe+γi)/2 − i(ω−ωm)]; t=1+r",
      "S_eff = S11 + S12 ρ S21/(1−S22 ρ)",
      "Star: Sij=1/2−δij; shifted planes: S′ij=e^(ikLi) Sij e^(ikLj)",
    ],
    references: [
      {
        title: "Fan, Suh & Joannopoulos (2003) · Temporal coupled-mode theory",
        url: "https://doi.org/10.1364/JOSAA.20.000569",
      },
      {
        title:
          "Wu et al. (2026) · Microwave interference between a spin ensemble and its mirror image, Phys. Rev. A 113, 053720",
        url: "https://doi.org/10.1103/swf5-ynd5",
      },
    ],
  },
  yig: {
    description: [
      "Static-field macrospin, small-angle Kittel resonance, and passive two-mode dynamics are separate models.",
      "靜態場巨自旋、小角度 Kittel 共振及被動兩模態動力學分別為不同模型。",
    ],
    equations: [
      "dm/dt = −γabs [m×B + α m×(m×B)]/(1+α²)",
      "tan(θ/2)=tan(θ₀/2) exp[−αγabsBt/(1+α²)]",
      "ωK²=γabs²[B₀+Bₐ+μ₀(Nx−Nz)Mₛ][B₀+Bₐ+μ₀(Ny−Nz)Mₛ]",
      "Heff=[[ωc,g],[g,ωK]] − i(WW†+Γi)/2; x(t)=exp(−iHeff t)x(0)",
    ],
    references: [
      {
        title: "Rameshti et al. (2022) · Cavity magnonics",
        url: "https://doi.org/10.1016/j.physrep.2022.06.001",
      },
      {
        title:
          "Tabuchi et al. (2014) · Hybridizing ferromagnetic magnons and microwave photons",
        url: "https://doi.org/10.1103/PhysRevLett.113.083603",
      },
    ],
  },
  bandgap: {
    description: [
      "A lossless1D dielectric/transmission-line model.3D geometry depicts its two-layer spatial sequence.",
      "無損一維介電／傳輸線模型；三維幾何顯示其雙層空間序列。",
    ],
    equations: [
      "Mj=[[cosδj,−iZj sinδj],[−i sinδj/Zj,cosδj]]; δj=ω nj dj/v",
      "cos(Ka)=tr(MA MB)/2; |tr(Mcell)/2|>1 → forbidden Bloch interval",
      "Finite N: stable scattering cascade; R=|r|², T=|t|²; R+T=1",
    ],
    references: [
      {
        title:
          "Joannopoulos et al. · Photonic Crystals (official open textbook)",
        url: "https://ab-initio.mit.edu/book/",
      },
      {
        title:
          "John (1987) · Strong localization of photons in dielectric superlattices",
        url: "https://doi.org/10.1103/PhysRevLett.58.2486",
      },
    ],
  },
  gse: {
    description: [
      "One collective oscillator couples to a flat bidirectional Markov reservoir at three positions.",
      "單一集體振盪模態透過三個位置耦合到平坦雙向 Markov 儲庫。",
    ],
    equations: [
      "FR=Σcp exp(+ikxp); FL=Σcp exp(−ikxp); k=ω/v",
      "κR=κ₀|FR|²/2; κL=κ₀|FL|²/2; κeff=κR+κL",
      "Equal real weights: κeff/κ₀=(1+2cosφ)²",
      "Σret=−iκ₀ Σpq cp cq* exp(ik|xp−xq|)/2; ΔLS=Re Σret",
      "τmax × max(Γbright, bandwidth) ≪ 1 (Markov applicability)",
    ],
    references: [
      {
        title:
          "Kockum, Delsing & Johansson (2014) · Frequency-dependent relaxation and Lamb shifts",
        url: "https://doi.org/10.1103/PhysRevA.90.013837",
      },
      {
        title:
          "Wang et al. (2022) · Giant spin ensembles in waveguide magnonics",
        url: "https://doi.org/10.1038/s41467-022-35174-9",
      },
    ],
  },
};
export function TheoryReferencePanel({
  snapshot,
  zh,
}: {
  snapshot: Snapshot;
  zh: boolean;
}) {
  const t = theory[snapshot.sceneId];
  return (
    <section
      className="sl-theory"
      data-model={snapshot.modelId}
      data-revision={snapshot.configRevision}
      aria-label={zh ? "理論與參考文獻" : "Theory & References"}
    >
      <div>
        <span className="sl-overline">THEORY & REFERENCES</span>
        <h3>
          {zh ? "每一個畫面，都有模型依據。" : "The model behind every view."}
        </h3>
        <p>{t.description[zh ? 1 : 0]}</p>
      </div>
      <div>
        <h4>{zh ? "方程與慣例" : "Equations & conventions"}</h4>
        <div className="sl-equations">
          {t.equations.map((e) => (
            <p key={e}>{e}</p>
          ))}
        </div>
        <p>
          {zh
            ? "時間 exp(−iωt)，正向傳播 exp(+ikx)。內部角頻率／能量衰減率為 rad/s，振幅衰減為能量率的一半。"
            : "Time exp(−iωt), forward propagation exp(+ikx). Internal angular frequencies and energy decay rates use rad/s; amplitude decays at half the energy rate."}
        </p>
        <h4>{zh ? "假設與限制" : "Assumptions & limitations"}</h4>
        {snapshot.assumptions.map((x, i) => (
          <p key={i}>{x[zh ? 1 : 0]}</p>
        ))}
        <h4>{zh ? "科學文獻" : "Scientific references"}</h4>
        <ul>
          {t.references.map((r) => (
            <li key={r.url}>
              <a href={r.url} target="_blank" rel="noreferrer">
                {r.title} ↗
              </a>
            </li>
          ))}
        </ul>
        <small>
          {snapshot.modelId} · v{snapshot.modelVersion} · revision{" "}
          {snapshot.configRevision}
        </small>
      </div>
    </section>
  );
}
