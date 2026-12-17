import { CodeGeneratorPhotos } from "./CodeGeneratorPhotos";
import { useI18n } from "../../i18n/useI18n";
import { equipmentUnits, type EquipmentId } from "./config/equipment";
const copy = {
  "zh-TW": {
    title: "實驗室儀器",
    lead: "回到全景，點選標籤，從不同角度認識每一台儀器。",
    creator: "Code Generator 人物照片",
  },
  en: {
    title: "Laboratory instruments",
    lead: "Return to the overview and choose a label to explore each instrument from every angle.",
    creator: "Code Generator portrait",
  },
};
export function InstrumentsCatalog({
  onSelect,
}: {
  onSelect: (id: EquipmentId) => void;
}) {
  const { locale } = useI18n(),
    c = copy[locale];
  return (
    <section
      className="setup-instruments page-main"
      aria-labelledby="instruments-title"
    >
      <header className="setup-instruments__intro">
        <div>
          <p className="eyebrow">QEL / INSTRUMENTS</p>
          <h2 id="instruments-title">{c.title}</h2>
          <p className="lead">{c.lead}</p>
        </div>
      </header>
      <nav className="setup-equipment-index" aria-label={c.title}>
        {equipmentUnits.map((unit) => (
          <button
            key={unit.id}
            type="button"
            onClick={() => onSelect(unit.id)}
            data-equipment-index={unit.id}
          >
            {unit.label[locale]} <span aria-hidden="true">↗</span>
          </button>
        ))}
      </nav>
      <div
        className="setup-code-generators"
        aria-labelledby="code-generators-title"
      >
        <div>
          <p className="eyebrow">QEL / PEOPLE</p>
          <h3 id="code-generators-title">Code Generator</h3>
        </div>
        <CodeGeneratorPhotos />
      </div>
    </section>
  );
}
