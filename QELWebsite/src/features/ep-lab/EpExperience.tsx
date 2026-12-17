import { useState } from "react";
import { useI18n } from "../../i18n/useI18n";
import { CpaExperience } from "../research-experience/CpaExperience";
import { AdvancedToggle } from "../private-lab/AdvancedToggle";
import { EpAnimation } from "./EpAnimation";
import { EpMeasurement } from "./EpMeasurement";
import { Formula } from "./Formula";
import {
  EP_ASSUMPTIONS,
  EP_MISCONCEPTIONS,
  EP_REFERENCES,
  EP_STEPS,
  EP_SYMBOLS,
} from "./epCopy";
import "./ep.css";

function EpTheory() {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const pick = <T,>(c: readonly [T, T]) => (zh ? c[1] : c[0]);
  return (
    <section className="ep-theory" aria-labelledby="ep-theory-title">
      <header className="ep-section-head">
        <p className="ep-eyebrow">
          {zh ? "理論與推導" : "Theory & derivation"}
        </p>
        <h3 id="ep-theory-title">
          {zh ? "動畫背後的模型" : "The model behind the animation"}
        </h3>
      </header>
      <div className="ep-theory-grid">
        <div>
          <h4>{zh ? "1. 耦合模方程" : "1. Coupled-mode equations"}</h4>
          {EP_STEPS[0]!.tex.map((t) => (
            <Formula key={t} tex={t} display />
          ))}
          <h4>
            {zh
              ? "2. 穩態與完美吸收條件"
              : "2. Steady state and the CPA condition"}
          </h4>
          <p>
            {zh
              ? "在頻率 ω 穩態驅動，a、b ∝ e^(−iωt)。消去 b 後："
              : "For a steady drive at ω, a, b ∝ e^(−iωt). Eliminating b:"}
          </p>
          <Formula
            display
            tex={String.raw`a\Big[i(\omega_c-\omega)+\tfrac{\kappa_1+\kappa_2+\kappa_{\rm int}}{2}+\frac{g^{2}}{i(\omega_m-\omega)+\gamma_m/2}\Big]=\sqrt{\kappa_1}\,s_1^{+}+\sqrt{\kappa_2}\,s_2^{+}`}
          />
          <p>
            {zh
              ? "要求兩個輸出都為零，sⱼ⁺ = √κⱼ · a，得到："
              : "Requiring both outputs to vanish, sⱼ⁺ = √κⱼ · a, gives:"}
          </p>
          <Formula
            display
            tex={String.raw`\big(\omega_c-\omega+i\Gamma\big)\big(\omega_m-\omega-i\tfrac{\gamma_m}{2}\big)-g^{2}=0\ \Longleftrightarrow\ \det\!\big(H_{\rm CPA}-\omega\big)=0`}
          />
          {EP_STEPS[1]!.tex.map((t) => (
            <Formula key={t} tex={t} display />
          ))}
          <h4>
            {zh
              ? "3. 例外點與線形"
              : "3. The exceptional point and the line shape"}
          </h4>
          {EP_STEPS[2]!.tex.map((t) => (
            <Formula key={t} tex={t} display />
          ))}
          <Formula
            display
            tex={String.raw`H_{\rm pole}=\begin{pmatrix}\omega_c-i\tfrac{\kappa_1+\kappa_2+\kappa_{\rm int}}{2} & g\\ g & \omega_m-i\gamma_m/2\end{pmatrix}\quad(\text{passive poles: a different EP})`}
          />
          <p className="ep-note">
            {zh
              ? "程式測試確認：能量守恆 Pin − Pout = κint|a|² + γm|b|²、零點位置符合解析式、EP 處漏出功率隨 δ⁴ 增加（一般 CPA 為 δ²），以及 Zhang 2017 的衰減率給出 g/2π ≈ 1.5 MHz 的例外點。"
              : "Verified by automated tests: energy balance Pin − Pout = κint|a|² + γm|b|², analytic zero positions, δ⁴ leakage at the EP (δ² for ordinary CPA), and an EP at g/2π ≈ 1.5 MHz for the Zhang 2017 rates."}
          </p>
        </div>
        <div>
          <h4>{zh ? "符號與單位" : "Symbols & units"}</h4>
          <table className="ep-table ep-symbols">
            <tbody>
              {EP_SYMBOLS.map(([tex, text, unit]) => (
                <tr key={tex}>
                  <th>
                    <Formula tex={tex} />
                  </th>
                  <td>{pick(text)}</td>
                  <td>{unit}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <h4>{zh ? "假設與限制" : "Assumptions & limits"}</h4>
          <ul>
            {EP_ASSUMPTIONS.map((a) => (
              <li key={a[0]}>{pick(a)}</li>
            ))}
          </ul>
          <h4>{zh ? "常見誤解" : "Common misconceptions"}</h4>
          <ul className="ep-misconceptions">
            {EP_MISCONCEPTIONS.map((a) => (
              <li key={a[0]}>{pick(a)}</li>
            ))}
          </ul>
          <h4>{zh ? "參考文獻" : "References"}</h4>
          <ol className="ep-refs">
            {EP_REFERENCES.map(([id, url, text]) => (
              <li key={id}>
                <a href={url} target="_blank" rel="noreferrer">
                  <strong>{id}</strong> {pick(text)}
                </a>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  );
}

export default function EpExperience({
  active,
  advanced = false,
  onAdvancedChange = () => {},
}: {
  active: boolean;
  advanced?: boolean;
  onAdvancedChange?: (on: boolean) => void;
}) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const [view, setView] = useState<"animation" | "measurement">("animation");
  return (
    <div className="ep-lab">
      <header className="ep-hero">
        <p className="ep-eyebrow">
          QEL / {zh ? "例外點" : "Exceptional point"}
        </p>
        <h2>EP</h2>
        <p>
          {zh
            ? "兩個模態在例外點不只頻率相同，連模態本身都合而為一。這裡用腔磁振子的雙埠相干吸收來看它。"
            : "At an exceptional point two modes share not just a frequency but the same mode shape. Here we see it through coherent two-port absorption in cavity magnonics."}
        </p>
      </header>
      <div
        className="ep-view-switch"
        role="group"
        aria-label={zh ? "EP 內容" : "EP content"}
      >
        <button
          type="button"
          aria-pressed={view === "animation"}
          onClick={() => setView("animation")}
        >
          <small>01</small>
          {zh ? "看懂原理" : "Understand"}
        </button>
        <button
          type="button"
          aria-pressed={view === "measurement"}
          onClick={() => setView("measurement")}
        >
          <small>02</small>
          {zh ? "動手計算" : "Calculate"}
        </button>
      </div>
      {view === "animation" ? (
        <>
          <EpAnimation />
          <EpTheory />
        </>
      ) : (
        <>
          <AdvancedToggle on={advanced} onChange={onAdvancedChange} zh={zh} />
          <EpMeasurement advanced={advanced} />
          <details className="ep-basic-cpa">
            <summary>
              {zh
                ? "先備知識：單一共振器的相干完美吸收（CPA）"
                : "Prerequisite: coherent perfect absorption with one resonator (CPA)"}
            </summary>
            <p>
              {zh
                ? "EP 實驗建立在 CPA 上。先在只有一個共振器、沒有磁振子的情況下理解 CPA。"
                : "The EP experiment is built on CPA. Start with a single resonator and no magnon."}
            </p>
            <CpaExperience
              mode={advanced ? "advanced" : "basic"}
              enabled={active && view === "measurement"}
            />
          </details>
        </>
      )}
    </div>
  );
}
