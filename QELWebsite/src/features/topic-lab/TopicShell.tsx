// Shared layout for theory topics: hero → Understand / Calculate switch.
// Understand = model-driven animation with step formulas + full theory block.
// Calculate = the existing scientific calculator, with one advanced switch.
import { useState, type ReactNode } from "react";
import { useI18n } from "../../i18n/useI18n";
import { AdvancedToggle } from "../private-lab/AdvancedToggle";
import { Formula } from "../ep-lab/Formula";
import "../ep-lab/ep.css";
import "./topic.css";

export type Copy = readonly [en: string, zh: string];

export type TheorySection = Readonly<{
  heading: Copy;
  text?: Copy;
  tex?: readonly string[];
}>;

export type TheoryContent = Readonly<{
  sections: readonly TheorySection[];
  symbols: readonly (readonly [string, Copy, string])[];
  assumptions: readonly Copy[];
  misconceptions: readonly Copy[];
  references: readonly (readonly [string, string, Copy])[];
  verified?: Copy;
}>;

export function TheoryBlock({ content }: { content: TheoryContent }) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const pick = (c: Copy) => (zh ? c[1] : c[0]);
  return (
    <section className="ep-theory" aria-labelledby="topic-theory-title">
      <header className="ep-section-head">
        <p className="ep-eyebrow">
          {zh ? "理論與推導" : "Theory & derivation"}
        </p>
        <h3 id="topic-theory-title">
          {zh ? "動畫背後的模型" : "The model behind the animation"}
        </h3>
      </header>
      <div className="ep-theory-grid">
        <div>
          {content.sections.map((s, i) => (
            <div key={s.heading[0]} className="topic-theory-section">
              <h4>
                {i + 1}. {pick(s.heading)}
              </h4>
              {s.text && <p>{pick(s.text)}</p>}
              {s.tex?.map((t) => (
                <Formula key={t} tex={t} display />
              ))}
            </div>
          ))}
          {content.verified && (
            <p className="ep-note">{pick(content.verified)}</p>
          )}
        </div>
        <div>
          <h4>{zh ? "符號與單位" : "Symbols & units"}</h4>
          <table className="ep-table ep-symbols">
            <tbody>
              {content.symbols.map(([tex, text, unit]) => (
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
            {content.assumptions.map((a) => (
              <li key={a[0]}>{pick(a)}</li>
            ))}
          </ul>
          <h4>{zh ? "常見誤解" : "Common misconceptions"}</h4>
          <ul className="ep-misconceptions">
            {content.misconceptions.map((a) => (
              <li key={a[0]}>{pick(a)}</li>
            ))}
          </ul>
          <h4>{zh ? "參考文獻" : "References"}</h4>
          <ol className="ep-refs">
            {content.references.map(([id, url, text]) => (
              <li key={id + url}>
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

export function TopicShell({
  eyebrow,
  title,
  lead,
  understand,
  calculate,
  advanced,
  onAdvancedChange,
}: {
  eyebrow: Copy;
  title: string;
  lead: Copy;
  understand: ReactNode;
  calculate: (visible: boolean) => ReactNode;
  advanced: boolean;
  onAdvancedChange: (on: boolean) => void;
}) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const [view, setView] = useState<"understand" | "calculate">("understand");
  return (
    <div className="ep-lab topic-lab">
      <header className="ep-hero">
        <p className="ep-eyebrow">QEL / {zh ? eyebrow[1] : eyebrow[0]}</p>
        <h2>{title}</h2>
        <p>{zh ? lead[1] : lead[0]}</p>
      </header>
      <div
        className="ep-view-switch"
        role="group"
        aria-label={zh ? `${title} 內容` : `${title} content`}
      >
        <button
          type="button"
          aria-pressed={view === "understand"}
          onClick={() => setView("understand")}
        >
          <small>01</small>
          {zh ? "看懂原理" : "Understand"}
        </button>
        <button
          type="button"
          aria-pressed={view === "calculate"}
          onClick={() => setView("calculate")}
        >
          <small>02</small>
          {zh ? "動手計算" : "Calculate"}
        </button>
      </div>
      <div hidden={view !== "understand"}>{understand}</div>
      <div hidden={view !== "calculate"}>
        <AdvancedToggle on={advanced} onChange={onAdvancedChange} zh={zh} />
        {calculate(view === "calculate")}
      </div>
    </div>
  );
}
