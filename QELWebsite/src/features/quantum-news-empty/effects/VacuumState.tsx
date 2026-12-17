import { Stage } from "../visuals";
import { useQuantumText } from "../copy";
export function VacuumState() {
  const t = useQuantumText();
  return (
    <>
      <Stage label={t("vacuum")}>
        {[0, 1, 2, 3].map((i) => (
          <ellipse
            key={i}
            cx="240"
            cy="135"
            rx={90 + i * 36}
            ry={26 + i * 21}
            className={`qe-vacuum-ring qe-line qe-muted qe-ring-${i}`}
          />
        ))}
        <rect
          x="171"
          y="76"
          width="138"
          height="118"
          rx="59"
          className="qe-ground"
        />
        <text x="240" y="155" textAnchor="middle" className="qe-ket">
          |0⟩
        </text>
      </Stage>
      <p className="qe-caption">{t("vacuum")}</p>
    </>
  );
}
