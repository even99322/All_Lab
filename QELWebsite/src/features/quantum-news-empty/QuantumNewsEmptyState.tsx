import { useState } from "react";
import { useI18n } from "../../i18n/useI18n";
import { effectCopy, useQuantumText } from "./copy";
import { effectRegistry } from "./registry";
import "./quantum-news.css";
/** index is page-owned. No effect-selection controls or persistence. */
export function QuantumNewsEmptyState({ index }: { index: number }) {
  const { locale } = useI18n(),
    t = useQuantumText(),
    copy = effectCopy(index, locale === "en");
  const Effect = effectRegistry[index];
  if (!Effect) throw new RangeError("Unknown quantum effect.");
  const [paused, setPaused] = useState(false);
  return (
    <section
      className="quantum-news-empty"
      data-effect={index}
      data-paused={paused}
      aria-labelledby="quantum-effect-title"
    >
      <p className="qe-label">QEL / NEWS &amp; ANNOUNCEMENTS</p>
      <div className="qe-composition">
        <div className="qe-visual">
          <Effect />
          {(index === 1 || index === 6) && (
            <button
              type="button"
              className="qe-motion-toggle"
              aria-pressed={paused}
              onClick={() => setPaused(!paused)}
            >
              {t(paused ? "play" : "pause")}
            </button>
          )}
        </div>
        <div className="qe-copy">
          <h2 id="quantum-effect-title" lang="en">
            {copy.title}
          </h2>
          {locale !== "en" && <p className="qe-name">{copy.name}</p>}
          <p className="qe-joke">{copy.joke}</p>
          <p className="qe-result">{copy.result}</p>
          <p className="qe-empty-message">{t("empty")}</p>
        </div>
      </div>
      <p className="qe-footnote">{t("schematic")}</p>
    </section>
  );
}
