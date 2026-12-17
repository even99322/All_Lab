import { useState } from "react";
import { Stage } from "../visuals";
import { gaussianPath } from "../paths";
import { useQuantumText } from "../copy";
export function Uncertainty() {
  const [width, setWidth] = useState(0.85);
  const t = useQuantumText();
  const a = gaussianPath(28, 218, 202, width),
    b = gaussianPath(262, 452, 202, 1 / width);
  return (
    <>
      <Stage label={t("uncertaintyNote")}>
        <path d="M28 202H218M262 202H452" className="qe-line qe-muted" />
        <path d={`${a}L218 202H28Z`} className="qe-soft" />
        <path d={a} className="qe-line" />
        <path d={`${b}L452 202H262Z`} className="qe-soft" />
        <path d={b} className="qe-line qe-secondary" />
        <text x="123" y="60" textAnchor="middle">
          σ₁ = {width.toFixed(2)}
        </text>
        <text x="357" y="60" textAnchor="middle">
          σ₂ = {(1 / width).toFixed(2)}
        </text>
        <text x="123" y="240" textAnchor="middle">
          A
        </text>
        <text x="357" y="240" textAnchor="middle">
          B
        </text>
      </Stage>
      <label className="qe-control">
        {t("width")}
        <output>{width.toFixed(2)}</output>
        <input
          type="range"
          min="0.4"
          max="1.8"
          step="0.01"
          value={width}
          onChange={(e) => setWidth(Number(e.target.value))}
        />
      </label>
      <p className="qe-caption">{t("uncertaintyNote")}</p>
    </>
  );
}
