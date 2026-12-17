import { useIllustrativePlayback } from "../animation";
import { Stage } from "../visuals";
import { useQuantumText } from "../copy";
export function EnergyTransition() {
  const p = useIllustrativePlayback(),
    t = useQuantumText();
  return (
    <>
      <Stage label={t("transitionNote")}>
        {[62, 132, 211].map((y, i) => (
          <g key={y}>
            <path
              d={`M100 ${y}H414`}
              className={`qe-line ${i < 2 ? "qe-muted" : ""}`}
            />
            <text x="49" y={y + 7}>
              E{["₂", "₁", "₀"][i]}
            </text>
          </g>
        ))}
        <circle
          key={p.run}
          cx="240"
          cy="211"
          r="9"
          className={p.playing ? "qe-solid qe-excitation" : "qe-solid"}
          onAnimationEnd={p.finish}
        />
      </Stage>
      <button
        className="qe-action"
        type="button"
        disabled={p.playing}
        onClick={p.play}
      >
        {t("excite")}
      </button>
      <p role="status" className="qe-caption">
        {p.playing ? "E₀ → E₂ → E₀" : `E₀ · ${t("ground")}`}
      </p>
      <p className="qe-caption">{t("transitionNote")}</p>
    </>
  );
}
