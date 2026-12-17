import { useState } from "react";
import { Stage } from "../visuals";
import { gaussianPath } from "../paths";
import { useQuantumText } from "../copy";
const curve = gaussianPath(40, 440, 210, 0.8, 142);
export function Wavefunction() {
  const [x, setX] = useState(0);
  const t = useQuantumText();
  const px = 240 + (x * 200) / 3,
    py = 210 - 142 * Math.exp((-x * x) / (2 * 0.8 * 0.8));
  return (
    <>
      <Stage
        label={t("wave")}
        onPointerMove={(e) => {
          if (e.pointerType !== "mouse" && e.buttons === 0) return;
          const r = e.currentTarget.getBoundingClientRect();
          setX(
            Math.max(
              -3,
              Math.min(
                3,
                ((((e.clientX - r.left) / r.width) * 480 - 240) * 3) / 200,
              ),
            ),
          );
        }}
      >
        <path d="M40 42V210H445" className="qe-line qe-muted" />
        <path d={`${curve}L440 210H40Z`} className="qe-soft" />
        <path d={curve} className="qe-line" />
        <path d={`M${px} 47V210`} className="qe-line qe-cursor" />
        <circle cx={px} cy={py} r="5" className="qe-solid" />
        <text x="48" y="34">
          |ψ|²
        </text>
        <text x="430" y="242">
          x
        </text>
      </Stage>
      <label className="qe-control">
        {t("position")}
        <output>x = {x.toFixed(2)}</output>
        <input
          type="range"
          min="-3"
          max="3"
          step="0.01"
          value={x}
          onChange={(e) => setX(Number(e.target.value))}
        />
      </label>
      <p className="qe-caption">
        {t("wave")}
        <br />
        {t("waveNote")}
      </p>
    </>
  );
}
