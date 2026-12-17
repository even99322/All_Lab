import { useIllustrativePlayback } from "../animation";
import { Stage } from "../visuals";
import { wavePath } from "../paths";
import { useQuantumText } from "../copy";
export function PerfectAbsorption() {
  const p = useIllustrativePlayback(),
    t = useQuantumText();
  return (
    <>
      <Stage label={t("cpaNote")}>
        <path d="M23 160H457" className="qe-line qe-muted" />
        <g
          key={p.run}
          className={p.playing ? "qe-cpa-arrival" : ""}
          onAnimationEnd={p.finish}
        >
          <path d={wavePath(24, 199, 133, 17)} className="qe-line" />
          <path d={wavePath(456, 281, 133, 17)} className="qe-line" />
        </g>
        <path
          d="M159 177H195L187 171M321 177H285L293 171"
          className="qe-line"
        />
        <rect
          x="204"
          y="86"
          width="72"
          height="98"
          rx="25"
          className="qe-glass"
        />
        <circle cx="240" cy="134" r="18" className="qe-solid qe-core" />
        <path
          d="M230 77V50M250 77V50M230 53 225 60M250 53 255 60"
          className="qe-line qe-muted"
        />
        <text x="240" y="33" textAnchor="middle">
          {t("dissipation")}
        </text>
        <text x="68" y="222" textAnchor="middle">
          a₁ →
        </text>
        <text x="412" y="222" textAnchor="middle">
          ← a₂
        </text>
        <text x="240" y="222" textAnchor="middle">
          b₁ = b₂ = 0
        </text>
      </Stage>
      <button className="qe-action" type="button" onClick={p.play}>
        {t("replay")}
      </button>
      <p className="qe-caption">{t("cpaNote")}</p>
    </>
  );
}
