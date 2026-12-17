import { useEffect, useRef } from "react";
import { MediaSlot } from "../../components/media/MediaSlot";
import { useI18n } from "../../i18n/useI18n";
import { CodeGeneratorPhotos } from "./CodeGeneratorPhotos";
import { catalog } from "./config/catalog";
import {
  equipmentInfo,
  equipmentUnit,
  equipmentUnits,
  type EquipmentId,
} from "./config/equipment";
const copy = {
  "zh-TW": {
    back: "回到儀器全景",
    about: "簡介",
    uses: "作用與用途",
    source: "官方產品資料",
    photo: "實拍照片",
    select: "選擇儀器",
    pause: "暫停旋轉",
    resume: "繼續旋轉",
    hint: "慢速旋轉 · 可暫停觀察",
    static: "靜態檢視",
    region: "儀器介紹",
  },
  en: {
    back: "Back to overview",
    about: "About",
    uses: "Role and applications",
    source: "Official product information",
    photo: "Lab photograph",
    select: "Choose an instrument",
    pause: "Pause rotation",
    resume: "Resume rotation",
    hint: "Slow rotation · pause to inspect",
    static: "Static view",
    region: "Instrument details",
  },
};
export function InstrumentDetail({
  id,
  playing,
  animated,
  onClose,
  onSelect,
  onPlaying,
}: {
  id: EquipmentId;
  playing: boolean;
  animated: boolean;
  onClose: () => void;
  onSelect: (id: EquipmentId) => void;
  onPlaying: () => void;
}) {
  const { locale } = useI18n(),
    c = copy[locale],
    unit = equipmentUnit(id),
    info = equipmentInfo[unit.kind],
    item = catalog.find((item) => item.id === unit.catalogId)!;
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
  }, [id]);
  if (id === "code-generator")
    return (
      <aside
        className="setup-instrument-detail setup-people-detail"
        aria-label="Code Generator"
        data-instrument-detail={id}
      >
        <button
          className="setup-instrument-back"
          type="button"
          onClick={onClose}
        >
          ← {c.back}
        </button>
        <p className="eyebrow">QEL / PEOPLE</p>
        <h2 ref={heading} tabIndex={-1}>
          Code Generator
        </h2>
        <CodeGeneratorPhotos />
        <label className="setup-instrument-switch">
          {c.select}
          <select
            value={id}
            onChange={(e) => onSelect(e.target.value as EquipmentId)}
          >
            {equipmentUnits.map((unit) => (
              <option key={unit.id} value={unit.id}>
                {unit.label[locale]}
              </option>
            ))}
          </select>
        </label>
      </aside>
    );
  return (
    <aside
      className="setup-instrument-detail"
      aria-label={c.region}
      data-instrument-detail={id}
    >
      <button className="setup-instrument-back" type="button" onClick={onClose}>
        ← {c.back}
      </button>
      <p className="eyebrow">QEL / INSTRUMENTS</p>
      <h2 ref={heading} tabIndex={-1}>
        {item.name[locale]}
      </h2>
      <p className="setup-instrument-model">{info.model}</p>
      <h3>{c.about}</h3>
      <p>{info.intro[locale]}</p>
      <h3>{c.uses}</h3>
      <ul>
        {info.uses.map((use, i) => (
          <li key={i}>{use[locale]}</li>
        ))}
      </ul>
      {info.source && (
        <a
          className="editorial-text-link"
          href={info.source}
          target="_blank"
          rel="noopener noreferrer"
        >
          {c.source} ↗
        </a>
      )}
      <div className="setup-instrument-player">
        <button
          type="button"
          onClick={onPlaying}
          disabled={!animated}
          aria-label={playing ? c.pause : c.resume}
        >
          {playing ? "Ⅱ" : "▶"} {playing ? c.pause : c.resume}
        </button>
        <span>{animated ? c.hint : c.static}</span>
      </div>
      <label className="setup-instrument-switch">
        {c.select}
        <select
          value={id}
          onChange={(e) => onSelect(e.target.value as EquipmentId)}
        >
          {equipmentUnits.map((unit) => (
            <option key={unit.id} value={unit.id}>
              {unit.label[locale]}
            </option>
          ))}
        </select>
      </label>
      <details className="setup-instrument-photo">
        <summary>{c.photo}</summary>
        <MediaSlot
          spec={{
            id: "instrument-photo",
            ratio: "landscape",
            fit: "contain",
            image: item.image,
          }}
          label={item.name[locale] + " · " + c.photo}
        />
      </details>
    </aside>
  );
}
