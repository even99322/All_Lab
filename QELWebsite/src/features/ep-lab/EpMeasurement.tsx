import { useMemo, useState } from "react";
import { useI18n } from "../../i18n/useI18n";
import { PhysicsSlider } from "../physics-lab/controls";
import { ScientificPlot, type Curve } from "../physics-lab/ScientificPlot";
import {
  ZHANG_2017,
  eigen2,
  input,
  matchedInput,
  poleHamiltonian,
  steadyState,
  summarize,
  type EpConfig,
} from "../../physics/models/ep/model.ts";
import { MHZ, OMEGA0 } from "./epSimulation";

type Preset = "teaching" | "zhang";
type Params = {
  g: number;
  detuning: number;
  kappa1: number;
  kappa2: number;
  kappaInt: number;
  gammaM: number;
  phaseDeg: number;
  matched: boolean;
};
const PRESETS: Record<Preset, Params> = {
  teaching: {
    g: 2.5,
    detuning: 0,
    kappa1: 2,
    kappa2: 2,
    kappaInt: 1,
    gammaM: 3,
    phaseDeg: 0,
    matched: true,
  },
  // EP-01 measured rates (amplitude rates ×2 → energy rates).
  zhang: {
    g: ZHANG_2017.g / MHZ,
    detuning: 0,
    kappa1: ZHANG_2017.kappa1 / MHZ,
    kappa2: ZHANG_2017.kappa2 / MHZ,
    kappaInt: ZHANG_2017.kappaInt / MHZ,
    gammaM: ZHANG_2017.gammaM / MHZ,
    phaseDeg: 0,
    matched: true,
  },
};

const config = (p: Params): EpConfig => ({
  omegaC: OMEGA0,
  omegaM: OMEGA0 + p.detuning * MHZ,
  kappa1: p.kappa1 * MHZ,
  kappa2: p.kappa2 * MHZ,
  kappaInt: p.kappaInt * MHZ,
  gammaM: p.gammaM * MHZ,
  g: p.g * MHZ,
});

export function EpMeasurement({ advanced }: { advanced: boolean }) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const [preset, setPreset] = useState<Preset>("teaching");
  const [p, setP] = useState<Params>(PRESETS.teaching);
  const [cursor, setCursor] = useState(0);
  const set = (key: keyof Params) => (value: number) =>
    setP((old) => ({ ...old, [key]: value }));
  const c = useMemo(() => config(p), [p]);
  const drive = useMemo(() => {
    if (p.matched) return matchedInput(c);
    return input(
      1,
      Math.sqrt(p.kappa2 / p.kappa1),
      (p.phaseDeg * Math.PI) / 180,
    );
  }, [c, p.matched, p.kappa1, p.kappa2, p.phaseDeg]);
  const span = 8;
  const spectrum = useMemo(
    () =>
      Array.from({ length: 401 }, (_, i) => {
        const d = -span + (2 * span * i) / 400;
        return { x: d, y: steadyState(c, OMEGA0 + d * MHZ, drive).absorption };
      }),
    [c, drive],
  );
  const summary = useMemo(() => summarize(c, 1e-3), [c]);
  const branches = useMemo(() => {
    const re0: { x: number; y: number }[] = [],
      re1: { x: number; y: number }[] = [],
      im: { x: number; y: number }[] = [];
    for (let i = 0; i <= 250; i++) {
      const g = (5 * i) / 250;
      const z = summarize({ ...c, g: g * MHZ }).zeros;
      re0.push({ x: g, y: (z[0].re - OMEGA0) / MHZ });
      re1.push({ x: g, y: (z[1].re - OMEGA0) / MHZ });
      im.push({ x: g, y: Math.abs(z[1].im - z[0].im) / 2 / MHZ });
    }
    return { re0, re1, im };
  }, [c]);
  const at = steadyState(c, OMEGA0 + cursor * MHZ, drive);
  const best = spectrum.reduce((a, b) => (b.y > a.y ? b : a));
  const poles = eigen2(poleHamiltonian(c));
  const phaseText = {
    unbroken: zh
      ? "未破缺（兩個實數 CPA 頻率）"
      : "unbroken (two real CPA frequencies)",
    exceptional: zh ? "例外點" : "exceptional point",
    broken: zh ? "已破缺（無實數 CPA）" : "broken (no real-axis CPA)",
  }[summary.phase];
  const spectrumCurves: Curve[] = [
    {
      id: "A",
      label: zh ? "吸收 A(Δ)" : "Absorption A(Δ)",
      points: spectrum,
      color: 1,
    },
  ];
  const branchCurves: Curve[] = [
    {
      id: "r0",
      label: zh ? "Re ω₁ − ω₀" : "Re ω₁ − ω₀",
      points: branches.re0,
      color: 1,
    },
    {
      id: "r1",
      label: zh ? "Re ω₂ − ω₀" : "Re ω₂ − ω₀",
      points: branches.re1,
      color: 2,
    },
    {
      id: "im",
      label: zh ? "|Im(ω₂ − ω₁)| / 2" : "|Im(ω₂ − ω₁)| / 2",
      points: branches.im,
      color: 3,
      dashed: true,
    },
  ];
  return (
    <section className="ep-measure" aria-labelledby="ep-measure-title">
      <header className="ep-section-head">
        <p className="ep-eyebrow">{zh ? "動手計算" : "Calculate"}</p>
        <h3 id="ep-measure-title">
          {zh
            ? "雙埠相干吸收：找出例外點"
            : "Two-port coherent absorption: locate the EP"}
        </h3>
        <p>
          {zh
            ? "模擬 VNA 兩埠同時輸入的量測：調 g、損耗與輸入，觀察兩個吸收頻率在例外點合併。"
            : "Simulates a coherent two-port drive: tune g, the losses and the inputs, and watch the two absorption frequencies merge at the EP."}
        </p>
      </header>
      <div className="ep-measure-grid">
        <div className="ep-plots">
          <ScientificPlot
            title={zh ? "吸收頻譜" : "Absorption spectrum"}
            curves={spectrumCurves}
            xMin={-span}
            xMax={span}
            yMin={0}
            yMax={1}
            xLabel={zh ? "驅動頻率 − ω₀ / MHz" : "Drive − ω₀ / MHz"}
            yLabel={zh ? "吸收 / 輸入" : "Absorbed / input"}
            cursor={cursor}
            onInspect={setCursor}
          />
          <p className="ep-plot-note">
            {cursor.toFixed(2)} MHz · {zh ? "吸收" : "absorption"}{" "}
            {(at.absorption * 100).toFixed(3)}% · {zh ? "最大" : "max"}{" "}
            {(best.y * 100).toFixed(3)}% @ {best.x.toFixed(2)} MHz
          </p>
          <ScientificPlot
            title={zh ? "CPA 頻率隨 g 變化" : "CPA frequencies versus g"}
            curves={branchCurves}
            xMin={0}
            xMax={5}
            yMin={-5}
            yMax={5}
            xLabel="g / 2π / MHz"
            yLabel="MHz"
            cursor={p.g}
            formatX={(v) => v.toFixed(1)}
          />
          <p className="ep-plot-note">
            {zh
              ? "實線：H_CPA 本徵值實部；虛線：兩本徵值虛部差的一半。兩條實線在例外點合併後，虛線開始增加。"
              : "Solid: real parts of the H_CPA eigenvalues; dashed: half their imaginary splitting. After the solid lines merge at the EP, the dashed line rises."}
          </p>
        </div>
        <div className="ep-panel">
          <label className="ep-select">
            <span>{zh ? "參數組" : "Preset"}</span>
            <select
              value={preset}
              onChange={(e) => {
                const next = e.target.value as Preset;
                setPreset(next);
                setP(PRESETS[next]);
              }}
            >
              <option value="teaching">
                {zh
                  ? "PT 平衡教學組（EP 在 1.5 MHz）"
                  : "PT-balanced teaching set (EP at 1.5 MHz)"}
              </option>
              <option value="zhang">
                {zh
                  ? "EP-01 論文衰減率（Zhang 2017）"
                  : "EP-01 measured rates (Zhang 2017)"}
              </option>
            </select>
          </label>
          <PhysicsSlider
            label="g / 2π"
            unit="MHz"
            value={p.g}
            min={0}
            max={5}
            step={0.01}
            onChange={set("g")}
          />
          <PhysicsSlider
            label={
              zh ? "磁振子失諧 (ωm − ωc)/2π" : "Magnon detuning (ωm − ωc)/2π"
            }
            unit="MHz"
            value={p.detuning}
            min={-3}
            max={3}
            step={0.01}
            onChange={set("detuning")}
          />
          <PhysicsSlider
            label="γm / 2π"
            unit="MHz"
            value={p.gammaM}
            min={0.2}
            max={6}
            step={0.01}
            onChange={set("gammaM")}
          />
          <PhysicsSlider
            label="κint / 2π"
            unit="MHz"
            value={p.kappaInt}
            min={0}
            max={6}
            step={0.01}
            onChange={set("kappaInt")}
          />
          {advanced && (
            <>
              <PhysicsSlider
                label="κ₁ / 2π"
                unit="MHz"
                value={p.kappa1}
                min={0.1}
                max={6}
                step={0.01}
                onChange={set("kappa1")}
              />
              <PhysicsSlider
                label="κ₂ / 2π"
                unit="MHz"
                value={p.kappa2}
                min={0.1}
                max={6}
                step={0.01}
                onChange={set("kappa2")}
              />
            </>
          )}
          <button
            type="button"
            className="ep-toggle"
            aria-pressed={p.matched}
            onClick={() => setP((old) => ({ ...old, matched: !old.matched }))}
          >
            <span aria-hidden="true" className="ep-toggle-dot" />
            {zh
              ? "匹配輸入（同相、|s₂/s₁| = √(κ₂/κ₁)）"
              : "Matched input (in phase, |s₂/s₁| = √(κ₂/κ₁))"}
          </button>
          {!p.matched && (
            <PhysicsSlider
              label={zh ? "相對相位" : "Relative phase"}
              unit="°"
              value={p.phaseDeg}
              min={0}
              max={360}
              step={1}
              onChange={set("phaseDeg")}
            />
          )}
          <dl className="ep-readouts">
            <div>
              <dt>{zh ? "狀態" : "Phase"}</dt>
              <dd data-phase={summary.phase}>{phaseText}</dd>
            </div>
            <div>
              <dt>{zh ? "EP 耦合 (Γ+γm/2)/2" : "EP coupling (Γ+γm/2)/2"}</dt>
              <dd>{(summary.epCoupling / MHZ).toFixed(3)} MHz</dd>
            </div>
            <div>
              <dt>{zh ? "PT 平衡差 Γ − γm/2" : "PT balance Γ − γm/2"}</dt>
              <dd>{(summary.balanceResidual / MHZ).toFixed(3)} MHz</dd>
            </div>
          </dl>
          {advanced && (
            <table className="ep-table">
              <caption>
                {zh
                  ? "零點與極點（相對 ω₀，MHz）"
                  : "Zeros and poles (relative to ω₀, MHz)"}
              </caption>
              <thead>
                <tr>
                  <th />
                  <th>{zh ? "實部" : "Re"}</th>
                  <th>{zh ? "虛部" : "Im"}</th>
                </tr>
              </thead>
              <tbody>
                {[
                  ["CPA ω₁", summary.zeros[0]],
                  ["CPA ω₂", summary.zeros[1]],
                  [zh ? "極點 1" : "pole 1", poles[0]],
                  [zh ? "極點 2" : "pole 2", poles[1]],
                ].map(([name, z]) => (
                  <tr key={name as string}>
                    <th>{name as string}</th>
                    <td>
                      {(((z as { re: number }).re - OMEGA0) / MHZ).toFixed(3)}
                    </td>
                    <td>{((z as { im: number }).im / MHZ).toFixed(3)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </section>
  );
}
