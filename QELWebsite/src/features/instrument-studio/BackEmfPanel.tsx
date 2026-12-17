import { GlassRange } from "../../components/controls/GlassRange";
import { useEffect, useId, useRef, useState } from "react";
import { backEmf, emfNumber } from "./backEmf";
import { dcCourseTarget } from "./state";
import type { Lang } from "./content";
const times = [10, 1, 0.1, 0.01];
function SensitivityChart({
  inductance,
  current,
  time,
  zh,
}: {
  inductance: number;
  current: number;
  time: number;
  zh: boolean;
}) {
  const container = useRef<HTMLDivElement>(null),
    id = useId();
  const [width, setWidth] = useState(640);
  useEffect(() => {
    const node = container.current;
    if (!node || typeof ResizeObserver === "undefined") return;
    const resize = new ResizeObserver((entries) => {
      const next = entries[0]?.contentRect.width;
      if (next) setWidth(Math.max(220, next));
    });
    resize.observe(node);
    return () => resize.disconnect();
  }, []);
  const small = width < 440,
    height = small ? 310 : 345,
    left = small ? 48 : 62,
    right = 20,
    top = 32,
    bottom = height - 65;
  const minX = Math.min(-2, Math.floor(Math.log10(time))),
    maxX = Math.max(3, Math.ceil(Math.log10(time)));
  const at = (t: number) =>
    backEmf({
      inductanceMh: inductance,
      initialCurrentMa: current,
      fallTimeMs: t,
    })!.voltageV;
  const minY = Math.floor(Math.log10(Math.min(at(10 ** maxX), 30))),
    maxY = Math.ceil(Math.log10(Math.max(at(10 ** minX), 30)));
  const x = (t: number) =>
    left + ((Math.log10(t) - minX) / (maxX - minX)) * (width - left - right);
  const y = (v: number) =>
    bottom - ((Math.log10(v) - minY) / (maxY - minY)) * (bottom - top);
  const strideX = Math.max(1, Math.ceil((maxX - minX) / (small ? 4 : 6))),
    strideY = Math.max(1, Math.ceil((maxY - minY) / 5));
  const xticks = Array.from(
    { length: maxX - minX + 1 },
    (_, i) => minX + i,
  ).filter((_, i) => i % strideX === 0);
  const yticks = Array.from(
    { length: maxY - minY + 1 },
    (_, i) => minY + i,
  ).filter((_, i) => i % strideY === 0);
  const curve = Array.from({ length: 101 }, (_, i) => {
    const t = 10 ** (minX + (i / 100) * (maxX - minX));
    return `${i ? "L" : "M"}${x(t)},${y(at(t))}`;
  }).join(" ");
  const selected = at(time),
    pointX = x(time),
    pointY = y(selected),
    below = y(30);
  return (
    <div className="emf-chart" ref={container}>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-labelledby={id}>
        <title id={id}>
          {zh
            ? `假設電感 ${inductance} mH，${current} mA 歸零：時間越短，平均自感電壓越高`
            : `Assumed inductance ${inductance} mH, ${current} mA to zero: shorter fall means higher average induced voltage`}
        </title>
        <rect
          className="emf-chart__upper"
          x={left}
          y={top}
          width={width - left - right}
          height={below - top}
        />
        {yticks.map((v) => (
          <g key={v}>
            <line
              className="emf-grid"
              x1={left}
              x2={width - right}
              y1={y(10 ** v)}
              y2={y(10 ** v)}
            />
            <text x={left - 8} y={y(10 ** v) + 4} textAnchor="end">
              {emfNumber(10 ** v)}
            </text>
          </g>
        ))}
        {xticks.map((v) => (
          <g key={v}>
            <line
              className="emf-grid"
              x1={x(10 ** v)}
              x2={x(10 ** v)}
              y1={top}
              y2={bottom}
            />
            <text x={x(10 ** v)} y={bottom + 22} textAnchor="middle">
              {emfNumber(10 ** v)}
            </text>
          </g>
        ))}
        <text x={left} y={18}>
          {zh ? "平均自感電壓 |ε|（V）" : "Average induced |ε| (V)"}
        </text>
        <line
          className="emf-reference"
          x1={left}
          x2={width - right}
          y1={below}
          y2={below}
        />
        <text
          className="emf-reference-label"
          x={width - right - 4}
          y={Math.min(bottom - 4, below + 16)}
          textAnchor="end"
        >
          {zh ? "30 V 參考線 · 非箝位" : "30 V reference · not a clamp"}
        </text>
        <path className="emf-curve" d={curve} />
        <line
          className="emf-selected-line"
          x1={pointX}
          x2={pointX}
          y1={top}
          y2={bottom}
        />
        <circle className="emf-selected" cx={pointX} cy={pointY} r={5} />
        <text
          className="emf-selected-label"
          x={Math.min(width - right - 10, Math.max(left + 10, pointX))}
          y={Math.min(bottom - 12, Math.max(top + 18, pointY - 13))}
          textAnchor={pointX > width * 0.7 ? "end" : "start"}
        >
          {emfNumber(selected)} V
        </text>
        <text x={left} y={height - 10}>
          {small
            ? zh
              ? "← 更快"
              : "← faster"
            : zh
              ? "← 下降更快"
              : "← faster fall"}
        </text>
        <text x={width - right} y={height - 10} textAnchor="end">
          {small
            ? "Δt (ms · log)"
            : zh
              ? "歸零時間 Δt（ms，對數軸）"
              : "Fall time Δt (ms, log scale)"}
        </text>
      </svg>
    </div>
  );
}
export function BackEmfPanel({ locale }: { locale: Lang }) {
  const zh = locale === "zh-TW";
  const [inductance, setInductance] = useState("100"),
    [fallTime, setFallTime] = useState("0.1"),
    [current, setCurrent] = useState(100);
  const l = Number(inductance),
    t = Number(fallTime);
  const result = backEmf({
    inductanceMh: l,
    initialCurrentMa: current,
    fallTimeMs: t,
  });
  const allowed = result !== null && l <= 1e6 && t >= 0.000001 && t <= 1e6;
  const sliderMin = Math.min(-2, allowed ? Math.floor(Math.log10(t)) : -2),
    sliderMax = Math.max(3, allowed ? Math.ceil(Math.log10(t)) : 3);
  return (
    <section
      className="emf-panel"
      aria-label={
        zh ? "反衝電壓計算與圖表" : "Flyback voltage calculator and chart"
      }
    >
      <header className="emf-heading">
        <div>
          <span className="studio-kicker">INDUCTIVE KICK / L × ΔI ÷ Δt</span>
          <h2>
            {zh
              ? "電流突變，電壓會有多高？"
              : "A sudden current change. How high is the voltage?"}
          </h2>
        </div>
        <span className="studio-pill">
          {zh ? "條件計算 · 非實測" : "CONDITIONAL · NOT MEASURED"}
        </span>
      </header>
      <p className="emf-lead">
        {zh
          ? "你提出的情境：30 V 設定、100 mA 突然降至 0。30 V 與 100 mA 本身不足以決定反衝電壓，還需要線圈電感 L 與實際電流下降時間 Δt。"
          : "Your scenario: a 30 V setting and 100 mA suddenly falling to zero. Those two values alone do not determine flyback voltage; coil inductance L and the actual current fall time Δt are needed."}
      </p>
      <div className="emf-assumption">
        <span>
          {zh
            ? "電磁鐵電感與下降時間尚未提供"
            : "Coil inductance and fall time not provided"}
        </span>
        <p>
          {zh
            ? "以下先假設 L = 100 mH、Δt = 0.1 ms；你可修改參數比較。這些不是本實驗室電磁鐵的實測數據。"
            : "Start with assumed L = 100 mH and Δt = 0.1 ms; adjust them to compare. These are not measured values for this lab's electromagnet."}
        </p>
      </div>
      <div
        className="emf-current-choice"
        role="group"
        aria-label={zh ? "選擇比較電流" : "Choose comparison current"}
      >
        {[100, dcCourseTarget].map((i) => (
          <button
            key={i}
            aria-pressed={current === i}
            onClick={() => setCurrent(i)}
          >
            {i === 100
              ? zh
                ? "題目情境 100 mA"
                : "Scenario 100 mA"
              : zh
                ? "課程指定 140.330 mA"
                : "Course target 140.330 mA"}
          </button>
        ))}
      </div>
      <div className="emf-controls">
        <label>
          <span>
            {zh ? "假設電感 L" : "Assumed inductance L"}
            <small>mH</small>
          </span>
          <input
            aria-label={zh ? "假設電感 L（mH）" : "Assumed inductance L (mH)"}
            type="number"
            step="any"
            min="0.000001"
            max="1000000"
            value={inductance}
            onChange={(e) => setInductance(e.target.value)}
          />
        </label>
        <label>
          <span>
            {zh ? "假設歸零時間 Δt" : "Assumed fall time Δt"}
            <small>ms</small>
          </span>
          <input
            aria-label={
              zh ? "假設歸零時間 Δt（ms）" : "Assumed fall time Δt (ms)"
            }
            type="number"
            step="any"
            min="0.000001"
            max="1000000"
            value={fallTime}
            onChange={(e) => setFallTime(e.target.value)}
          />
        </label>
      </div>
      {allowed && result ? (
        <>
          <div
            className={
              "emf-results" +
              (result.voltageV > 30 ? " is-above-reference" : "")
            }
          >
            <div>
              <span>
                {zh
                  ? "條件式平均反衝電壓"
                  : "Conditional average flyback magnitude"}
              </span>
              <strong data-testid="emf-voltage">
                {emfNumber(result.voltageV)} <small>V</small>
              </strong>
              <p>
                {emfNumber(l / 1000)} H × {emfNumber(current / 1000)} A ÷{" "}
                {emfNumber(t / 1000)} s
              </p>
            </div>
            <div>
              <span>
                {zh
                  ? "儲存的磁場能量（固定 L）"
                  : "Stored magnetic energy (constant L)"}
              </span>
              <strong data-testid="emf-energy">
                {emfNumber(result.energyMj)} <small>mJ</small>
              </strong>
              <p>½ L I²</p>
              <span className="emf-ratio">
                {zh ? "30 V 參考值的" : "Relative to the 30 V reference:"}{" "}
                {emfNumber(result.voltageV / 30)} ×
              </span>
            </div>
          </div>
          <label className="emf-time-slider">
            <span>
              {zh
                ? "拖曳比較：越快歸零，平均反衝越高"
                : "Compare: faster fall, higher average flyback"}
              <b>{emfNumber(t)} ms</b>
            </span>
            <GlassRange
              aria-label={zh ? "比較電流歸零時間" : "Compare current fall time"}

              min={sliderMin}
              max={sliderMax}
              step="0.05"
              value={Math.log10(t)}
              onChange={(e) =>
                setFallTime(
                  String(Number((10 ** Number(e.target.value)).toPrecision(4))),
                )
              }
            />
          </label>
          <SensitivityChart inductance={l} current={current} time={t} zh={zh} />
          <div className="emf-comparison">
            {times.map((dt) => {
              const value = backEmf({
                inductanceMh: l,
                initialCurrentMa: current,
                fallTimeMs: dt,
              })!.voltageV;
              return (
                <button
                  key={dt}
                  aria-pressed={Math.abs(t - dt) < 1e-9}
                  onClick={() => setFallTime(String(dt))}
                >
                  <span>{dt} ms</span>
                  <strong>
                    {emfNumber(value)} <small>V</small>
                  </strong>
                </button>
              );
            })}
          </div>
        </>
      ) : (
        <p className="emf-invalid" role="alert">
          {zh
            ? "請輸入正且有限的 L 與 Δt。Δt = 0 的『瞬間』不能算成有限電壓；實際尖峰取決於電流路徑與保護電路。"
            : "Enter positive, finite L and Δt. An instantaneous Δt = 0 cannot yield a finite voltage; the actual peak depends on the current path and protection circuit."}
        </p>
      )}
      <div className="emf-explanation">
        <p>
          <b>|ε̄| ≈ L · |ΔI| / Δt</b>{" "}
          {zh
            ? "（固定電感、線性下降；此圖是平均自感電壓量級，不是尖峰預測。）"
            : "(Constant inductance and linear fall; this is average induced voltage, not a peak prediction.)"}
        </p>
        <p>
          {zh
            ? "30 V 設定不是反衝的箝位上限。顯示值歸零也不代表線圈實際電流同時歸零；實際波形受線圈電阻、續流／箝位電路與寄生電容影響。沒有實際 L、波形與電路資料，就無法判定這台電磁鐵的尖峰或損壞程度。"
            : "The 30 V setting is not a flyback clamp. A zero setpoint does not mean coil current instantly becomes zero; resistance, freewheeling/clamping and parasitic capacitance affect the waveform. Actual L, waveform and circuit data are required to determine this electromagnet's peak or damage risk."}
        </p>
      </div>
      <div className="emf-sources">
        <a
          href="https://openstax.org/books/university-physics-volume-2/pages/14-2-self-inductance-and-inductors"
          target="_blank"
          rel="noopener noreferrer"
        >
          {zh ? "自感關係式" : "Self-inductance"} ↗
        </a>
        <a
          href="https://openstax.org/books/university-physics-volume-2/pages/14-3-energy-in-a-magnetic-field"
          target="_blank"
          rel="noopener noreferrer"
        >
          {zh ? "磁場儲能" : "Magnetic energy"} ↗
        </a>
        <a
          href="https://www.ti.com/document-viewer/lit/html/SNVAA45"
          target="_blank"
          rel="noopener noreferrer"
        >
          {zh ? "感性負載反衝與箝位" : "Inductive flyback & clamping"} ↗
        </a>
      </div>
    </section>
  );
}
