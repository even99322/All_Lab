import { Stage } from "../visuals";
import { useQuantumText } from "../copy";
export function DarkState() {
  const t = useQuantumText();
  return (
    <>
      <Stage label={t("darkNote")}>
        <path d="M28 62H452M28 206H452" className="qe-line qe-muted" />
        <path d="M28 62H452M28 206H452" className="qe-line qe-dark-signal" />
        <ellipse
          cx="240"
          cy="134"
          rx="75"
          ry="49"
          className="qe-glass qe-dark-core"
        />
        <ellipse
          cx="240"
          cy="134"
          rx="49"
          ry="26"
          className="qe-line qe-muted"
        />
        <text x="240" y="142" textAnchor="middle" className="qe-symbol">
          |D⟩
        </text>
        <text x="44" y="35">
          IN
        </text>
        <text x="403" y="240">
          OUT
        </text>
      </Stage>
      <p className="qe-caption">{t("darkNote")}</p>
    </>
  );
}
