import { useState } from "react";
import { Stage } from "../visuals";
import { useQuantumText } from "../copy";
export function ZeroCoupling() {
  const [g, setG] = useState(0);
  const t = useQuantumText();
  return (
    <>
      <Stage label={t("couplingNote")}>
        <path d="M118 132H362" className="qe-line qe-muted" />
        <path
          d="M119 132H361"
          className="qe-line"
          style={{ strokeWidth: 1 + g * 6, opacity: 0.12 + 0.88 * g }}
          data-coupling={g}
        />
        <circle cx="82" cy="132" r="36" className="qe-glass" />
        <circle cx="398" cy="132" r="36" className="qe-glass" />
        <text x="82" y="199" textAnchor="middle">
          NEWS
        </text>
        <text x="398" y="199" textAnchor="middle">
          VISITOR
        </text>
        <text x="240" y="96" textAnchor="middle" className="qe-symbol">
          gᵥ = {g.toFixed(2)}
        </text>
      </Stage>
      <label className="qe-control">
        {t("coupling")}
        <output>{g.toFixed(2)}</output>
        <input
          type="range"
          min="0"
          max="1"
          step="0.01"
          value={g}
          onChange={(e) => setG(Number(e.target.value))}
        />
      </label>
      <p className="qe-caption">{t("couplingNote")}</p>
    </>
  );
}
