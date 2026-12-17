import { useMemo, useState } from "react";
import { useI18n } from "../../i18n/useI18n";
import { ScientificPlot } from "../physics-lab/ScientificPlot";
import type { Complex } from "../../physics/core/complex";
import {
  parameterScan,
  downloadScan,
  type CpaState,
  type ScanAxis,
} from "./cpaExport";
const complex = (z: Complex) =>
  `${z.re.toFixed(5)} ${z.im < 0 ? "−" : "+"} ${Math.abs(z.im).toFixed(5)}i`;
export function CpaAdvancedPanel({ state }: { state: CpaState }) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const [axis, setAxis] = useState<ScanAxis>("relativePhase");
  const scan = useMemo(() => parameterScan(state, axis), [state, axis]);
  const r = state.result;
  const phase = axis === "relativePhase",
    ratio = axis === "inputAmplitudeRatio";
  const scale = phase ? 180 / Math.PI : ratio ? 1 : 1 / (2 * Math.PI * 1e6);
  const max = phase ? 360 : ratio ? 2 : 6;
  const label = phase
    ? zh
      ? "相對相位 / °"
      : "Relative phase / °"
    : ratio
      ? zh
        ? "振幅比 / q"
        : "Amplitude ratio / q"
      : zh
        ? "內部損耗 γi/2π / MHz"
        : "Internal loss γi/2π / MHz";
  return (
    <section
      className="cpa-advanced"
      data-revision={r.configRevision}
      aria-label={zh ? "進階計算工具" : "Advanced calculation tools"}
    >
      <p className="eyebrow">ADVANCED / r{r.configRevision}</p>
      <h3>
        {zh ? "檢查同一份物理解。" : "Inspect the same physical solution."}
      </h3>
      <div className="cpa-advanced-grid">
        <div>
          <h4>{zh ? "散射矩陣 S" : "Scattering matrix S"}</h4>
          <pre aria-label="Scattering matrix">
            {r.scatteringMatrix
              .map((row) => row.map(complex).join("    "))
              .join("\n")}
          </pre>
          <p>
            {zh
              ? "列：輸出埠；欄：入射埠。雙向激發時，先作複數振幅相加，再計算功率。"
              : "Rows: output ports; columns: input ports. Add complex amplitudes before calculating the power of two-sided excitation."}
          </p>
          <h4>{zh ? "複數振幅" : "Complex amplitudes"}</h4>
          <dl>
            {[
              ...r.incidentAmplitudes.map((z, i) => ({
                name: `a${i + 1} / √W`,
                z,
              })),
              ...r.outgoingAmplitudes.map((z, i) => ({
                name: `b${i + 1} / √W`,
                z,
              })),
              { name: "x / √J", z: r.resonatorAmplitude },
            ].map(({ name, z }) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{complex(z)}</dd>
              </div>
            ))}
          </dl>
          <p>
            {zh
              ? "功率使用 1 W 參考歸一化；不是實驗室實際輸入功率。"
              : "Powers use a 1 W normalization reference, not a measured laboratory drive."}
          </p>
        </div>
        <div>
          <h4>{zh ? "參數掃描 · 401 點" : "Parameter scan · 401 points"}</h4>
          <label htmlFor="cpa-scan-axis">
            {zh ? "掃描參數" : "Scan parameter"}
          </label>
          <select
            id="cpa-scan-axis"
            value={axis}
            onChange={(e) => setAxis(e.target.value as ScanAxis)}
          >
            <option value="relativePhase">
              {zh ? "相對相位" : "Relative phase"}
            </option>
            <option value="inputAmplitudeRatio">
              {zh ? "入射振幅比" : "Input amplitude ratio"}
            </option>
            <option value="gammaInternal">
              {zh ? "內部損耗" : "Internal loss"}
            </option>
          </select>
          <ScientificPlot
            title={zh ? "CPA 參數掃描" : "CPA parameter scan"}
            curves={[
              {
                id: "parameter-absorption",
                label: zh ? "吸收比例" : "Absorption fraction",
                color: 1,
                points: scan.points.map((p) => ({
                  x: p.value * scale,
                  y: p.result.absorptionFraction ?? 0,
                })),
              },
            ]}
            xMin={0}
            xMax={max}
            yMin={0}
            yMax={1.04}
            xLabel={label}
            yLabel="Pabs / Pin"
          />
          <p>
            {zh
              ? "固定目前工作頻率與其他參數，只改變所選掃描軸。掃描不會修改目前工作點。"
              : "Only the selected axis varies; the operating frequency and other parameters stay fixed. Scanning does not modify the current operating point."}
          </p>
        </div>
      </div>
      <div className="cpa-exports">
        <button type="button" onClick={() => downloadScan(state.scan)}>
          {zh ? "匯出頻率掃描 CSV" : "Export frequency scan CSV"}
        </button>
        <button type="button" onClick={() => downloadScan(scan)}>
          {zh ? "匯出參數掃描 CSV" : "Export parameter scan CSV"}
        </button>
      </div>
      <p className="cpa-small">
        {zh
          ? "CSV 包含模型與設定版本、SI 單位、吸收比例及逐埠輸出功率；沒有實驗量測資料。"
          : "CSV includes model/config revisions, SI units, absorption fraction and each port output; it contains no experimental measurements."}
      </p>
    </section>
  );
}
