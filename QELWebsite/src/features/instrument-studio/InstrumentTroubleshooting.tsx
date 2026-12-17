import { useId, useState } from "react";
import { Link } from "react-router-dom";
import type { Lang } from "./content";
import { instruments } from "./content";
import type { Instrument } from "./state";
import {
  findTroubleshooting,
  troubleshooting,
  lastResortGuidance,
} from "./troubleshooting";
import "./troubleshooting.css";

export function InstrumentTroubleshooting({
  instrument,
  locale,
}: {
  instrument: Instrument;
  locale: Lang;
}) {
  // Instrument-keyed child resets help navigation only; instrument/course state stays in the parent.
  return (
    <TroubleshootingPanel
      key={instrument}
      instrument={instrument}
      locale={locale}
    />
  );
}
function TroubleshootingPanel({
  instrument,
  locale,
}: {
  instrument: Instrument;
  locale: Lang;
}) {
  const [query, setQuery] = useState("");
  const id = useId();
  const zh = locale === "zh-TW";
  const items = findTroubleshooting(instrument, query);
  const lastResort = lastResortGuidance[instrument];
  return (
    <details className="instrument-help" data-instrument={instrument}>
      <summary>
        <span className="instrument-help-mark" aria-hidden="true">
          ?
        </span>
        <span>
          <strong>
            {zh ? "真機常見問題與故障排查" : "Real-instrument troubleshooting"}
          </strong>
          <small>
            {instruments[instrument].model} ·{" "}
            {zh ? "依原廠手冊排查" : "Manufacturer-guided checks"}
          </small>
        </span>
        <span className="instrument-help-count">
          {troubleshooting[instrument].length}
        </span>
        <span className="instrument-help-chevron" aria-hidden="true">
          ⌄
        </span>
      </summary>
      <section
        className="instrument-help-content"
        aria-label={zh ? "依原廠手冊排查" : "Manufacturer-guided checks"}
      >
        <p className="instrument-help-intro">
          {zh
            ? "以下是實體儀器遇到問題時的手冊處理方法。展開相符症狀，依順序檢查。"
            : "These are manual-based checks for real instruments. Open the matching symptom and follow the checks in order."}
        </p>
        <div className="instrument-help-search">
          <label htmlFor={id}>
            {zh ? "搜尋目前儀器的問題" : "Search this instrument’s problems"}
          </label>
          <div>
            <input
              id={id}
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={
                zh
                  ? "例如：黑屏、過載、找不到設備"
                  : "Try display, overload, device…"
              }
            />
            {query && (
              <button type="button" onClick={() => setQuery("")}>
                {zh ? "清除" : "Clear"}
              </button>
            )}
          </div>
          <p role="status" aria-live="polite">
            {zh
              ? `${items.length} 項符合`
              : `${items.length} matching problems`}
          </p>
        </div>
        <div className="instrument-help-list">
          {items.length === 0 && (
            <p className="instrument-help-empty">
              {zh
                ? "找不到這個症狀。試試不同關鍵字，或清除搜尋查看全部問題。"
                : "No matching symptom. Try another word or clear the search to see all problems."}
            </p>
          )}
          {items.map((item) => (
            <details className="instrument-help-problem" key={item.id}>
              <summary>
                {item.title[locale]}
                <span aria-hidden="true">+</span>
              </summary>
              <div className="instrument-help-answer">
                <h3>
                  {zh ? "手冊建議的處理方法" : "Manual-recommended checks"}
                </h3>
                <ol>
                  {item.steps.map((step, i) => (
                    <li key={i}>{step[locale]}</li>
                  ))}
                </ol>
                <div className="instrument-help-links">
                  <a
                    href={item.reference.url}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {item.reference.label[locale]}{" "}
                    <span aria-hidden="true">↗</span>
                    <span className="sr-only">
                      {zh ? "（新分頁）" : " (new tab)"}
                    </span>
                  </a>
                  {item.video && (
                    <Link to="/workspace/videos">
                      {zh ? "前往校正影片庫" : "Open calibration video library"}{" "}
                      →
                    </Link>
                  )}
                </div>
              </div>
            </details>
          ))}
        </div>
        {lastResort && (
          <aside
            className="instrument-help-last-resort"
            aria-label={zh ? "僅限實機的最後手段" : "Real-hardware last resort"}
          >
            <span className="instrument-help-last-resort__label">
              {zh
                ? "實驗室補充 · 所有正常排查均無效後"
                : "LAB PROTOCOL · ONLY AFTER NORMAL RECOVERY FAILS"}
            </span>
            <h3>{lastResort.title[locale]}</h3>
            <p>{lastResort.condition[locale]}</p>
            <p>{lastResort.action[locale]}</p>
            <p>
              <strong>{lastResort.caution[locale]}</strong>
            </p>
            <a
              href={lastResort.reference.url}
              target="_blank"
              rel="noopener noreferrer"
            >
              {lastResort.reference.label[locale]} ↗
              <span className="sr-only">
                {zh ? "（新分頁）" : " (new tab)"}
              </span>
            </a>
          </aside>
        )}
        <p className="instrument-help-footnote">
          {zh
            ? "若仍無法排除，記錄完整錯誤訊息、機型、韌體版本與當時接線，交由儀器負責人依原廠支援流程處理。此區是說明文字，網站未連線到真機。"
            : "If unresolved, record the exact error, model, firmware and connections for the instrument supervisor and manufacturer support. This is reference text; the website is not connected to hardware."}
        </p>
        {instrument === "quantum" && (
          <p className="instrument-help-footnote">
            {zh
              ? "原廠線上手冊目前標示 SHFQC+；實機請核對對應型號、韌體與選件的版本。"
              : "The current online manual is labeled SHFQC+; match the edition to your actual model, firmware and options."}
          </p>
        )}
      </section>
    </details>
  );
}
