import { useIllustrativePlayback } from "../animation";
import { Stage } from "../visuals";
import { useQuantumText } from "../copy";
export function ResonanceScan() {
  const p = useIllustrativePlayback(),
    t = useQuantumText();
  return (
    <>
      <Stage label={t("scanNote")}>
        <path d="M42 50V207H441" className="qe-line qe-muted" />
        <path d="M42 145H438" className="qe-line" />
        <text x="49" y="36">
          Signal
        </text>
        <text x="347" y="239">
          Frequency
        </text>
        <g
          key={p.run}
          className={
            p.playing
              ? "qe-scan-cursor qe-scanning"
              : p.complete
                ? "qe-scan-cursor qe-scan-end"
                : "qe-scan-cursor"
          }
          onAnimationEnd={p.finish}
        >
          <path d="M42 61V207" className="qe-line qe-cursor" />
          <circle cx="42" cy="145" r="5" className="qe-solid" />
        </g>
      </Stage>
      <button
        className="qe-action"
        type="button"
        disabled={p.playing}
        onClick={p.play}
      >
        {t(p.playing ? "scanning" : "scan")}
      </button>
      <p className="qe-scan-status" role="status">
        {p.complete ? (
          <>
            SCAN COMPLETE
            <br />
            NO RESONANCE DETECTED
          </>
        ) : (
          "—"
        )}
      </p>
      <p className="qe-caption">{t("scanNote")}</p>
    </>
  );
}
