import { useState } from "react";
import { Stage } from "../visuals";
import { wavePath } from "../paths";
import { useQuantumText } from "../copy";
export function Bandgap() {
  const [f, setF] = useState(1);
  const t = useQuantumText(),
    stop = Math.abs(f - 1) < 0.18;
  return (
    <>
      <Stage label={t("bandNote")}>
        <rect x="150" y="68" width="228" height="127" className="qe-soft" />
        {Array.from({ length: 8 }, (_, i) => (
          <rect
            key={i}
            x={156 + i * 28}
            y="74"
            width="9"
            height="115"
            className="qe-period"
          />
        ))}
        <path d={wavePath(24, 150, 116, 12)} className="qe-line" />
        <path
          d={wavePath(150, 378, 116, 12, 0, (u) =>
            stop ? Math.exp(-5 * u) : 1,
          )}
          className="qe-line"
        />
        <path
          d={wavePath(378, 456, 116, stop ? 0 : 12)}
          className="qe-line"
          opacity={stop ? 0.25 : 1}
        />
        {stop && (
          <>
            <path
              d={wavePath(144, 24, 166, 10)}
              className="qe-line qe-secondary"
            />
            <path d="M91 207H42L50 201" className="qe-line qe-secondary" />
          </>
        )}
        <text x="264" y="45" textAnchor="middle">
          {t(stop ? "stop" : "pass")}
        </text>
        <text x="28" y="243">
          f / f₀ = {f.toFixed(2)}
        </text>
      </Stage>
      <label className="qe-control">
        {t("frequency")}
        <output>{f.toFixed(2)}</output>
        <input
          type="range"
          min="0.5"
          max="1.5"
          step="0.01"
          value={f}
          onChange={(e) => setF(Number(e.target.value))}
        />
      </label>
      <p className="qe-caption">{t("bandNote")}</p>
    </>
  );
}
