import { useLessonProgress, vnaProgressPrefix } from "./progress";
import { InstrumentTroubleshooting } from "./InstrumentTroubleshooting";
import { LearnedLabAccess } from "./LearnedLabAccess";
import {
  lazy,
  Suspense,
  useEffect,
  useReducer,
  useRef,
  useState,
  type MutableRefObject,
} from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useI18n } from "../../i18n/useI18n";
import { ScaleNotice } from "../../components/feedback/ScaleNotice";
import { useTheme } from "../../theme/useTheme";
import { Icon } from "../../components/primitives/Icon";
import { SceneBoundary } from "../experimental-setup/SceneBoundary";
import { instruments, lessons, messages, tx } from "./content";
import type { Lang, Text } from "./content";
import {
  currentRanges,
  voltageRanges,
  dcMaximum,
  dcCourseTarget,
  dcReducer,
  initialDc,
  vnaReducer,
  initialVna,
  quantumReducer,
  initialQuantum,
  waveformValues,
} from "./state";
import type { Instrument, QuantumState, QuantumAction } from "./state";
import { BackEmfPanel } from "./BackEmfPanel";
import { QuantumCourseGuide } from "./QuantumCourseGuide";
import { useQuantumCourse } from "./useQuantumCourse";
import "./instrument-studio.css";
const Model = lazy(() =>
  import("./InstrumentModel").then((m) => ({ default: m.InstrumentModel })),
);
const DcModel = lazy(() =>
  import("./GS200Model").then((m) => ({ default: m.GS200Model })),
);
const VnaModel = lazy(() =>
  import("./ZNAModel").then((m) => ({ default: m.ZNAModel })),
);
const warnings = new Set([
  "dcJumpBlocked",
  "remoteLocked",
  "rangeAccident",
  "accidentPrerequisite",
  "rampDown",
  "zeroOnFirst",
  "rangeLocked",
  "dcCap",
  "invalidNumber",
  "rfFirst",
  "vnaBounds",
  "calIncomplete",
  "sessionFirst",
  "uploadFirst",
  "notWaiting",
  "qaPrerequisite",
  "stopFirst",
  "quantumBounds",
]);
const local = (text: Text, locale: Lang) => text[locale];
function Field({
  label,
  value,
  unit,
  min,
  max,
  step = "any",
  disabled = false,
  onApply,
  pulse = false,
}: {
  label: string;
  value: number;
  unit?: string;
  min?: number;
  max?: number;
  step?: number | "any";
  disabled?: boolean;
  onApply: (value: number) => void;
  pulse?: boolean;
}) {
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (ref.current) ref.current.value = String(value);
  }, [value]);
  return (
    <form
      className={"studio-field" + (pulse ? " is-course-target" : "")}
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        const raw = ref.current?.value.trim();
        onApply(raw ? Number(raw) : NaN);
        if (ref.current) ref.current.value = String(value);
      }}
    >
      <label>
        <span>
          {label}
          {unit && <small>{unit}</small>}
        </span>
        <div>
          <input
            ref={ref}
            defaultValue={value}
            type="number"
            inputMode="decimal"
            min={min}
            max={max}
            step={step}
            disabled={disabled}
            aria-label={label}
          />
          <button
            type="submit"
            disabled={disabled}
            aria-label={label + " ENTER"}
          >
            ↵
          </button>
        </div>
      </label>
    </form>
  );
}
function Select({
  label,
  value,
  options,
  disabled = false,
  onChange,
  pulse = false,
}: {
  label: string;
  value: string | number;
  options: readonly (string | number)[];
  disabled?: boolean;
  onChange: (value: string) => void;
  pulse?: boolean;
}) {
  return (
    <label className={"studio-field" + (pulse ? " is-course-target" : "")}>
      <span>{label}</span>
      <select
        aria-label={label}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
      >
        {options.map((option) => (
          <option key={option} value={option}>
            {option}
          </option>
        ))}
      </select>
      {pulse && !disabled && (
        <button
          className="quantum-confirm"
          type="button"
          aria-label={label + " confirm"}
          onClick={() => onChange(String(value))}
        >
          ↵ {label}
        </button>
      )}
    </label>
  );
}
function Status({ note, locale }: { note: string; locale: Lang }) {
  return (
    <div
      className={"studio-status" + (warnings.has(note) ? " is-warning" : "")}
      role="status"
      aria-live="polite"
    >
      <span className="studio-status__dot" />
      {local(messages[note] ?? tx(note, note), locale)}
    </div>
  );
}
function PlotGrid() {
  return (
    <g className="studio-plot-grid">
      {Array.from({ length: 11 }, (_, i) => (
        <line
          key={"x" + i}
          x1={40 + i * 50}
          x2={40 + i * 50}
          y1="22"
          y2="202"
        />
      ))}
      {Array.from({ length: 7 }, (_, i) => (
        <line
          key={"y" + i}
          x1="40"
          x2="540"
          y1={22 + i * 30}
          y2={22 + i * 30}
        />
      ))}
    </g>
  );
}
function QuantumPlot({
  state: s,
  locale: l,
}: {
  state: QuantumState;
  locale: Lang;
}) {
  const path = waveformValues(s)
    .map(
      (v, i) => (i ? "L" : "M") + (40 + (i / 159) * 500) + "," + (112 - v * 85),
    )
    .join(" ");
  const duration = s.samples / s.rate;
  return (
    <div className="studio-chart">
      <div className="studio-chart__caption">
        <span>
          {s.channel.toUpperCase()} / {s.waveform.toUpperCase()}
        </span>
        <span>
          {l === "zh-TW"
            ? "基頻預覽 · 非實測"
            : "Baseband preview · not measured"}
        </span>
      </div>
      <svg
        viewBox="0 0 580 235"
        role="img"
        aria-label="Demonstration baseband waveform"
      >
        <PlotGrid />
        <path
          d={path}
          className={"studio-curve" + (s.running ? " is-running" : "")}
        />
        <text x="40" y="225">
          0 ns
        </text>
        <text x="460" y="225">
          {duration.toFixed(0)} ns
        </text>
      </svg>
      <div className="studio-chart__metrics">
        <span>
          RF <b>{(s.center + s.offset / 1000).toFixed(3)} GHz</b>
        </span>
        <span>
          A <b>{s.amplitude}</b>
        </span>
        <span>{s.running ? "PLAYING" : s.waiting ? "WAITING" : "STOPPED"}</span>
      </div>
    </div>
  );
}
function IQ({ state: s, locale: l }: { state: QuantumState; locale: Lang }) {
  return (
    <div className="studio-chart">
      <div className="studio-chart__caption">
        <span>QA RESULT / I + jQ</span>
        <span>
          {l === "zh-TW"
            ? "生成示範 · 非量子態判定"
            : "Generated demo · not state discrimination"}
        </span>
      </div>
      <svg
        viewBox="0 0 580 235"
        role="img"
        aria-label="Demonstration IQ points"
      >
        <PlotGrid />
        <line x1="40" x2="540" y1="112" y2="112" className="studio-marker" />
        <line x1="290" x2="290" y1="22" y2="202" className="studio-marker" />
        {s.results > 0 &&
          Array.from({ length: Math.min(s.length, 128) }, (_, i) => {
            const angle = i * 2.399;
            const radius = (25 * (0.3 + (i % 9) / 12)) / Math.sqrt(s.averages);
            return (
              <circle
                key={i}
                cx={335 + Math.cos(angle) * radius}
                cy={95 + Math.sin(angle) * radius}
                r="3"
                className="studio-iq-point"
              />
            );
          })}
        <text x="520" y="105">
          I
        </text>
        <text x="300" y="30">
          Q
        </text>
      </svg>
      <div className="studio-chart__metrics">
        <span>
          Length <b>{s.length}</b>
        </span>
        <span>
          Averages <b>{s.averages}</b>
        </span>
        <span>
          DEMO <b>{s.results}</b>
        </span>
      </div>
    </div>
  );
}
export function QuantumPanel({
  state: s,
  dispatch,
  locale: l,
  performRef,
}: {
  state: QuantumState;
  dispatch: (a: QuantumAction) => void;
  locale: Lang;
  // Lets the 3D model hotspots act through the course, so a hotspot press
  // counts toward the current task exactly like the matching panel button.
  performRef?: MutableRefObject<((a: QuantumAction) => void) | null>;
}) {
  const zh = l === "zh-TW",
    locked = !s.session || s.running || s.waiting || s.acquiring;
  const [tab, setTab] = useState("In/Out");
  const shownTab =
    s.channel === "sg" && ["QA Setup", "QA Result"].includes(tab)
      ? "AWG"
      : s.channel === "qa" && tab === "AWG"
        ? "QA Setup"
        : tab;
  const course = useQuantumCourse(s, dispatch, shownTab, setTab);
  const d = course.perform;
  useEffect(() => {
    if (!performRef) return;
    performRef.current = d;
    return () => {
      performRef.current = null;
    };
  });
  const pulse = (key: string, base = "") =>
    base + (course.pulse(key) ? " is-course-target" : "");
  const set = (key: keyof QuantumState, value: number | string) =>
    d({ type: "setting", key, value });
  return (
    <div className="quantum-panel">
      <QuantumCourseGuide course={course} zh={zh} />
      <div className="studio-panel-heading">
        <div>
          <span className="studio-kicker">LABONE / LOCAL DEMONSTRATION</span>
          <h2>
            {zh ? "生成、觸發，再讀出。" : "Generate. Trigger. Read out."}
          </h2>
        </div>
        <button
          className={pulse(
            "session",
            "studio-session" + (s.session ? " is-active" : ""),
          )}
          onClick={() => d({ type: "session" })}
        >
          {s.session ? "DEMO ●" : zh ? "啟動示範" : "Start demo"}
        </button>
      </div>
      <div className="studio-channel-switch">
        <button
          aria-pressed={s.channel === "sg"}
          className={
            course.pulse("channel") && course.channelTarget === "sg"
              ? "is-course-target"
              : ""
          }
          disabled={s.running || s.waiting || s.acquiring}
          onClick={() => set("channel", "sg")}
        >
          SG <span>Signal Generator</span>
        </button>
        <button
          aria-pressed={s.channel === "qa"}
          className={
            course.pulse("channel") && course.channelTarget === "qa"
              ? "is-course-target"
              : ""
          }
          disabled={s.running || s.waiting || s.acquiring}
          onClick={() => set("channel", "qa")}
        >
          QA <span>Quantum Analyzer</span>
        </button>
      </div>
      <QuantumPlot state={s} locale={l} />
      <div className="studio-toolbar">
        <button
          disabled={!s.session}
          className={pulse("output", s.output ? "is-active" : "")}
          onClick={() => d({ type: "output" })}
        >
          Output {s.output ? "ON" : "OFF"}
        </button>
        {s.channel === "qa" && (
          <button
            disabled={!s.session}
            className={pulse("input", s.input ? "is-active" : "")}
            onClick={() => d({ type: "input" })}
          >
            Input {s.input ? "ON" : "OFF"}
          </button>
        )}
        <button
          disabled={!s.session || s.running || s.acquiring}
          className={pulse("upload")}
          onClick={() => d({ type: "upload" })}
        >
          To Device · {zh ? "模擬" : "demo"}
        </button>
        <button
          disabled={!s.session || s.channel === "qa"}
          className={pulse("run")}
          onClick={() => d({ type: "run" })}
        >
          Run
        </button>
        <button
          className={pulse("stop")}
          disabled={!s.session}
          onClick={() => d({ type: "stop" })}
        >
          Stop
        </button>
      </div>
      <div className="studio-upload">
        <span>COMPILER / UPLOAD</span>
        <b>
          {s.uploaded
            ? zh
              ? "示範已準備 ✓"
              : "Demo prepared ✓"
            : zh
              ? "尚未準備"
              : "Not prepared"}
        </b>
        <small>
          {zh
            ? "操作發生在本機，沒有連線／上傳到儀器。"
            : "Local interaction only; no instrument connection or upload."}
        </small>
      </div>
      <div className="studio-tabs" aria-label="LabOne demonstration tabs">
        {[
          "In/Out",
          s.channel === "sg" ? "AWG" : "QA Setup",
          "Trigger",
          ...(s.channel === "qa" ? ["QA Result"] : []),
        ].map((name) => (
          <button
            key={name}
            className={pulse(`tab:${name}`)}
            aria-pressed={shownTab === name}
            onClick={() => setTab(name)}
          >
            {name}
          </button>
        ))}
      </div>
      {shownTab === "In/Out" && (
        <div className="studio-fields">
          <Field
            label="Center Frequency"
            pulse={course.pulse("center")}
            unit="GHz · 0.2 step"
            value={s.center}
            min={s.channel === "sg" ? 0.6 : 1}
            max={8}
            step={0.2}
            disabled={locked}
            onApply={(v) => set("center", v)}
          />
          <Field
            label="Digital Offset"
            pulse={course.pulse("offset")}
            unit="MHz"
            value={s.offset}
            min={-500}
            max={500}
            disabled={locked}
            onApply={(v) => set("offset", v)}
          />
          <Select
            label="Output Range (dBm)"
            pulse={course.pulse("range")}
            value={s.range}
            options={[-30, -25, -20, -15, -10, -5, 0, 5, 10]}
            disabled={locked}
            onChange={(v) => set("range", Number(v))}
          />
          {s.channel === "qa" && (
            <Select
              label="Input Range (dBm)"
              pulse={course.pulse("inputRange")}
              value={s.inputRange}
              options={[
                -50, -45, -40, -35, -30, -25, -20, -15, -10, -5, 0, 5, 10,
              ]}
              disabled={locked}
              onChange={(v) => set("inputRange", Number(v))}
            />
          )}
          <p className="studio-help">
            {zh
              ? "RF Range 是滿幅尺度。真機更換中心／Range 後至少等待 0.5 秒，取得資料時不得更改中心／Input Range。"
              : "RF Range is full-scale reference. Real hardware needs at least 0.5 s after center/range changes; do not change center/input range during acquisition."}
          </p>
        </div>
      )}
      {(shownTab === "AWG" || shownTab === "QA Setup") && (
        <>
          <div className="studio-fields">
            {s.channel === "qa" && (
              <Select
                label="Application Mode"
                pulse={course.pulse("mode")}
                value={s.mode}
                options={["spectroscopy", "readout"]}
                disabled={locked}
                onChange={(v) => set("mode", v)}
              />
            )}
            <Select
              label={zh ? "教學波形" : "Teaching waveform"}
              pulse={course.pulse("waveform")}
              value={s.waveform}
              options={["gaussian", "square", "sine"]}
              disabled={locked}
              onChange={(v) => set("waveform", v)}
            />
            <Field
              label="Amplitude (normalized)"
              pulse={course.pulse("amplitude")}
              value={s.amplitude}
              min={0}
              max={1}
              disabled={locked}
              onApply={(v) => set("amplitude", v)}
            />
            <Field
              label="Waveform Samples"
              pulse={course.pulse("samples")}
              value={s.samples}
              min={32}
              max={4096}
              step={16}
              disabled={locked}
              onApply={(v) => set("samples", v)}
            />
            <Select
              label="Sampling Rate (GSa/s)"
              pulse={course.pulse("rate")}
              value={s.rate}
              options={[2, 1, 0.5]}
              disabled={locked || s.channel === "qa"}
              onChange={(v) => set("rate", Number(v))}
            />
            {s.channel === "qa" && (
              <Field
                label="Integration Window"
                pulse={course.pulse("integration")}
                unit="ns · 4 step"
                value={s.integration}
                min={16}
                max={2000}
                step={4}
                disabled={locked}
                onApply={(v) => set("integration", v)}
              />
            )}
          </div>
          <div className="studio-recipe">
            <span>
              {s.channel === "sg" ? "AWG" : "READOUT PULSE GENERATOR"} ·{" "}
              {zh ? "練習流程" : "practice flow"}
            </span>
            <code>
              Waveform → {s.channel === "qa" ? "Readout Pulse" : "Sequence"} →
              To Device → {s.channel === "qa" ? "QA Result / Acquire" : "Run"}
            </code>
            <p>
              {zh
                ? "此處不是 SeqC 編譯器。只準備預定義示範波形，沒有真實積分權重或硬體 API。"
                : "This is not a SeqC compiler. It prepares predefined examples without real integration weights or hardware APIs."}
            </p>
          </div>
        </>
      )}
      {shownTab === "Trigger" && (
        <>
          <div className="studio-fields">
            <Select
              label="Trigger Source"
              pulse={
                course.pulse("trigger") && course.current?.event === "setting"
              }
              value={s.trigger}
              options={["immediate", "external"]}
              disabled={locked}
              onChange={(v) => set("trigger", v)}
            />
            <button
              className={pulse(
                course.current?.event === "trigger"
                  ? "trigger"
                  : "demo-trigger",
                "studio-primary",
              )}
              disabled={!s.waiting}
              onClick={() => d({ type: "trigger" })}
            >
              {zh ? "送出示範觸發" : "Send demo trigger"} <Icon name="arrow" />
            </button>
          </div>
          <p className="studio-help">
            {zh
              ? "External：To Device → Output ON → Run → Waiting → 示範觸發。Stop 不等於 Output OFF。"
              : "External: To Device → Output ON → Run → Waiting → demo trigger. Stop is distinct from Output OFF."}
          </p>
        </>
      )}
      {shownTab === "QA Result" && s.channel === "qa" && (
        <>
          <div className="studio-fields">
            <Field
              label="Result Length"
              pulse={course.pulse("length")}
              value={s.length}
              min={1}
              max={256}
              step={1}
              disabled={locked}
              onApply={(v) => set("length", v)}
            />
            <Field
              label="Averages"
              pulse={course.pulse("averages")}
              value={s.averages}
              min={1}
              max={256}
              step={1}
              disabled={locked}
              onApply={(v) => set("averages", v)}
            />
            <Select
              label="Averaging Mode"
              pulse={course.pulse("averaging")}
              value={s.averaging}
              options={["cyclic", "sequential"]}
              disabled={locked}
              onChange={(v) => set("averaging", v)}
            />
            <button
              className={pulse("acquire", "studio-primary")}
              disabled={!s.session || s.acquiring}
              onClick={() => d({ type: "acquire" })}
            >
              {s.acquiring ? "Acquiring…" : "Acquire · DEMO"}
            </button>
          </div>
          <IQ state={s} locale={l} />
          <p className="studio-help">
            {zh
              ? `目前 Length × Averages = ${s.length} × ${s.averages} = ${s.length * s.averages} 次有效讀出。示範等待時間不代表實機量測速度。`
              : `Length × Averages = ${s.length} × ${s.averages} = ${s.length * s.averages} readouts. The demo wait does not represent hardware acquisition time.`}
          </p>
          <p className="studio-help">
            {zh
              ? "未進行真實量子態判讀、校準或實體資料擷取。IQ 點只示範結果呈現方式。"
              : "No actual state discrimination, calibration or acquisition. IQ points demonstrate presentation only."}
          </p>
        </>
      )}
    </div>
  );
}
export function EquipmentStudioPage() {
  const { locale } = useI18n();
  const l = locale as Lang;
  const zh = l === "zh-TW";
  const { resolvedAppearance } = useTheme();
  const [params, setParams] = useSearchParams();
  const raw = params.get("instrument"),
    selected: Instrument = raw === "vna" || raw === "quantum" ? raw : "dc";
  const progressPrefix =
    selected === "dc"
      ? "dc-gs200-v2"
      : selected === "vna"
        ? vnaProgressPrefix
        : selected;
  const [dc, dispatchDc] = useReducer(dcReducer, initialDc);
  const [vna, dispatchVna] = useReducer(vnaReducer, initialVna);
  const [quantum, dispatchQuantum] = useReducer(quantumReducer, initialQuantum);
  const [lessonIndices, setLessonIndices] = useState<
    Record<Instrument, number>
  >({ dc: 0, vna: 0, quantum: 0 });
  const [completed, setCompleted] = useLessonProgress();
  const [front, setFront] = useState(selected !== "quantum");
  const [dcRevision, setDcRevision] = useState(0);
  const [quantumRevision, setQuantumRevision] = useState(0);
  const quantumPerform = useRef<((a: QuantumAction) => void) | null>(null);
  const [fallback, setFallback] = useState(false);
  const data = instruments[selected],
    list = lessons[selected],
    index = lessonIndices[selected],
    lesson = list[index] ?? list[0]!;
  const note =
    selected === "dc" ? dc.note : selected === "vna" ? vna.note : quantum.note;
  const setLesson = (next: number) =>
    setLessonIndices((previous) => ({
      ...previous,
      [selected]: Math.max(0, Math.min(list.length - 1, next)),
    }));
  const toggleComplete = () => {
    const key = progressPrefix + "-" + index;
    const next = completed.includes(key)
      ? completed.filter((v) => v !== key)
      : [...completed, key];
    setCompleted(next);
  };
  const advanceDc = () => {
    const key = "dc-gs200-v2-" + index;
    setCompleted((previous) => {
      const next = previous.includes(key) ? previous : [...previous, key];
      return next;
    });
    if (index < 6) setLesson(index + 1);
  };
  useEffect(() => {
    if (!vna.continuous || selected !== "vna") return;
    const timer = setInterval(() => {
      if (!document.hidden) dispatchVna({ type: "tick" });
    }, 1100);
    return () => clearInterval(timer);
  }, [vna.continuous, selected]);
  useEffect(() => {
    if (!quantum.acquiring) return;
    const timer = setTimeout(() => dispatchQuantum({ type: "finish" }), 800);
    return () => clearTimeout(timer);
  }, [quantum.acquiring]);
  const hotspots =
    selected === "dc"
      ? ["OUTPUT", "RANGE", "LEVEL"]
      : selected === "vna"
        ? ["Meas / Screen", "Stimulus", "Ports / Cal"]
        : ["QA In / Out", "SG Output", "Status / LabOne"];
  const hotspot = (i: number) => {
    setFront(true);
    if (selected === "dc") {
      if (i === 0) {
        dispatchDc({ type: "output" });
        setLesson(0);
      } else if (i === 1) {
        setLesson(2);
        const ranges = dc.mode === "current" ? currentRanges : voltageRanges;
        const currentIndex = (ranges as readonly number[]).indexOf(dc.range);
        dispatchDc({
          type: "range",
          value: ranges[(currentIndex + 1) % ranges.length]!,
        });
      } else {
        setLesson(3);
        dispatchDc({
          type: "level",
          value: Math.min(dcMaximum(dc), dc.level + dc.step),
        });
      }
    } else if (selected === "vna") setLesson(i === 0 ? 0 : i === 1 ? 1 : 5);
    else {
      const run = quantumPerform.current ?? dispatchQuantum;
      if (i < 2)
        run({
          type: "setting",
          key: "channel",
          value: i === 0 ? "qa" : "sg",
        });
      // Status / LabOne starts the demo; it never switches a running demo off.
      else if (!quantum.session) run({ type: "session" });
      setLesson(i === 0 ? 5 : 0);
    }
  };
  const readout =
    selected === "dc"
      ? dc.level.toFixed(3) + (dc.mode === "current" ? "mA" : "V")
      : selected === "vna"
        ? vna.start + "–" + vna.stop + "GHz"
        : (quantum.center + quantum.offset / 1000).toFixed(3) + "GHz";
  const active =
    selected === "dc"
      ? dc.output
      : selected === "vna"
        ? vna.rf
        : quantum.output;
  const count = completed.filter((v) =>
    v.startsWith(progressPrefix + "-"),
  ).length;
  const reset = () => {
    if (selected === "dc") {
      dispatchDc({ type: "reset" });
      if (!dc.output || dc.level === 0) {
        setDcRevision((r) => r + 1);
        setLesson(0);
      }
    } else if (selected === "vna") dispatchVna({ type: "reset" });
    else {
      dispatchQuantum({ type: "reset" });
      setQuantumRevision((revision) => revision + 1);
    }
  };
  const fallbackImage = (
    <img
      className="studio-model-fallback"
      src={
        selected === "quantum"
          ? "/instruments/quantum-controller.png"
          : selected === "vna"
            ? "/instruments/vna.png"
            : "/instruments/dc-source.png"
      }
      alt={
        data.model + (zh ? "原始儀器參考圖" : "original equipment reference")
      }
    />
  );
  return (
    <main className="instrument-studio">
      <div className="studio-breadcrumb">
        <Link to="/workspace">{zh ? "工作區" : "Workspace"}</Link>
        <span>/</span>
        <span>{zh ? "儀器與操作規範" : "Equipment & procedures"}</span>
      </div>
      <header className="studio-hero">
        <div>
          <p className="studio-kicker">QEL / INSTRUMENT STUDIO</p>
          <h1 aria-label={zh ? "儀器與操作規範" : "Equipment & procedures"}>
            {zh ? "儀器與操作規範" : "Instruments & operation"}
          </h1>
          <p>
            {zh
              ? "在可操作的示範中，理解儀器、設定與操作順序。"
              : "Understand instruments, settings and sequences in an interactive demonstration."}
          </p>
        </div>
        <div className="studio-hero__badge">
          <span>LOCAL SIMULATION</span>
          <p>
            {zh
              ? "教學模擬 · 無實機連線"
              : "Teaching simulation · no hardware connection"}
          </p>
        </div>
      </header>
      <LearnedLabAccess zh={zh} />
      <nav
        className="studio-instruments"
        aria-label={zh ? "選擇教學儀器" : "Choose training instrument"}
      >
        {(["dc", "vna", "quantum"] as const).map((id) => (
          <button
            key={id}
            aria-pressed={selected === id}
            onClick={() => {
              setParams({ instrument: id });
              setFront(id !== "quantum");
            }}
          >
            <span>{instruments[id].tag}</span>
            <div>
              <strong>{instruments[id].model}</strong>
              <small>{local(instruments[id].name, l)}</small>
            </div>
            <Icon name="arrow" />
          </button>
        ))}
      </nav>
      <div
        className={
          "studio-workbench" +
          (selected === "dc"
            ? " studio-workbench--dc"
            : selected === "vna"
              ? " studio-workbench--vna"
              : " studio-workbench--quantum")
        }
      >
        <section
          className="studio-main"
          aria-label={data.model + (zh ? "互動練習" : "interactive practice")}
        >
          <div className="studio-model">
            <div className="studio-model__header">
              <div>
                <span>{data.brand}</span>
                <h2>
                  {data.model}
                  <small>{local(data.category, l)}</small>
                </h2>
              </div>
              <div>
                <button
                  aria-label={zh ? "正面檢視" : "Front view"}
                  aria-pressed={front}
                  onClick={() => setFront(!front)}
                >
                  {front ? "3D" : zh ? "正面" : "Front"}
                </button>
                <a
                  href="/research/experimental-setup"
                  title={zh ? "查看原始實驗架設" : "View original apparatus"}
                >
                  <Icon name="arrow" />
                </a>
              </div>
            </div>
            {selected === "dc" && (
              <div className="gs200-course-target">
                <div>
                  <span>{zh ? "本課指定電流" : "COURSE TARGET CURRENT"}</span>
                  <strong data-testid="dc-course-target">
                    {dcCourseTarget.toFixed(3)} <small>mA</small>
                  </strong>
                </div>
                <p>
                  {zh
                    ? "30 V LIMIT · 200 mA 檔 · 教學單次調整最多 1 mA"
                    : "30 V LIMIT · 200 mA range · trainer change ≤1 mA per action"}
                </p>
              </div>
            )}
            <div className="studio-model__canvas">
              {selected === "vna" ? (
                <Suspense fallback={fallbackImage}>
                  <VnaModel
                    state={vna}
                    dispatch={dispatchVna}
                    front={front}
                    zh={zh}
                    light={resolvedAppearance === "light"}
                  />
                </Suspense>
              ) : fallback ? (
                selected === "dc" ? (
                  <Suspense fallback={fallbackImage}>
                    <DcModel
                      key={dcRevision}
                      onAdvance={advanceDc}
                      onFailure={() => setFallback(true)}
                      state={dc}
                      dispatch={dispatchDc}
                      lesson={index}
                      front={true}
                      zh={zh}
                      light={resolvedAppearance === "light"}
                      fallback
                    />
                  </Suspense>
                ) : (
                  fallbackImage
                )
              ) : (
                <SceneBoundary
                  key={selected}
                  fallback={fallbackImage}
                  onFailure={() => setFallback(true)}
                >
                  <Suspense
                    fallback={
                      <div className="studio-model-loading">
                        {zh
                          ? "正在準備儀器模型…"
                          : "Preparing instrument model…"}
                      </div>
                    }
                  >
                    {selected === "dc" ? (
                      <DcModel
                        key={dcRevision}
                        onAdvance={advanceDc}
                        onFailure={() => setFallback(true)}
                        state={dc}
                        dispatch={dispatchDc}
                        lesson={index}
                        front={front}
                        zh={zh}
                        light={resolvedAppearance === "light"}
                      />
                    ) : (
                      <Model
                        instrument={selected}
                        readout={readout}
                        active={active}
                        front={front}
                        onHotspot={hotspot}
                        light={resolvedAppearance === "light"}
                      />
                    )}
                  </Suspense>
                </SceneBoundary>
              )}
            </div>
            <div className="studio-model__footer">
              <span>
                {fallback
                  ? zh
                    ? "參考圖模式 · 面板仍可操作"
                    : "Reference-image mode · controls still work"
                  : zh
                    ? selected !== "quantum"
                      ? "實機照片重建正面 · 點擊按鍵操作"
                      : "沿用實驗架設模型 · 拖曳查看"
                    : selected !== "quantum"
                      ? "Photo-rebuilt front · select panel keys"
                      : "Shared apparatus model · drag to inspect"}
              </span>
              <ScaleNotice className="studio-scale-notice" />
              {selected === "dc" && (
                <span className="gs200-pan-hint">
                  {zh
                    ? "左右滑動看完整面板 · 提示會帶到目前按鍵"
                    : "Swipe across the panel · guidance reveals the current key"}
                </span>
              )}
              <span className="studio-dot-label">
                <i />
                {selected === "dc"
                  ? zh
                    ? "依 Pulse Ring 指引練習"
                    : "Follow the Pulse Ring"
                  : selected === "vna"
                    ? zh
                      ? "點擊觸控功能鍵"
                      : "Select touchscreen keys"
                    : zh
                      ? "點擊熱點探索"
                      : "Select a hotspot"}
              </span>
            </div>
            {selected === "dc" && (
              <section
                className="gs200-esc-guide"
                aria-label={zh ? "ESC 與軟體控制" : "ESC and software control"}
              >
                <div className="gs200-esc-guide__heading">
                  <span className="studio-kicker">ESC / LOCAL</span>
                  <span className={"studio-pill" + (dc.remote ? " is-on" : "")}>
                    {dc.remote ? "REMOTE" : "LOCAL"}
                  </span>
                </div>
                <h3>
                  {zh
                    ? "軟體控制後，先用 ESC 接回面板。"
                    : "After software control, use ESC to regain the panel."}
                </h3>
                <p>
                  {zh
                    ? "實驗室常用軟體調整電流。REMOTE 燈亮時，面板調整／設定鍵會鎖住；準備手動操作，先暫停軟體中的掃描或連續控制，再按左側 ESC（LOCAL）。REMOTE 熄滅、面板恢復操作，原電流、Range、LIMIT 與 OUTPUT 狀態保留。"
                    : "The lab often adjusts current through software. With REMOTE lit, panel adjustment/settings keys are locked. Before taking manual control, pause the software sweep or continuous control, then press the left ESC (LOCAL) key. REMOTE turns off and panel operation returns; current, Range, LIMIT and OUTPUT are retained."}
                </p>
                <p>
                  {zh
                    ? "LOCAL 時，ESC 可返回上一層選單，或取消尚未確認的輸入。ESC 不會把電流歸零，也不會關 OUTPUT；若控制器啟用 GP-IB Local Lockout，需由控制軟體解除，不能靠 ESC 接回。"
                    : "In LOCAL mode, ESC returns to the previous menu or cancels an unconfirmed input. ESC does not zero current or turn OUTPUT off. If the controller enables GP-IB Local Lockout, it must release that lock; ESC cannot regain local control."}
                </p>
                <div className="gs200-esc-guide__actions">
                  <button
                    onClick={() => dispatchDc({ type: "remote-demo" })}
                    disabled={!dc.power || dc.remote}
                  >
                    {zh
                      ? "示範：軟體接管 REMOTE"
                      : "Demo: software takes REMOTE control"}
                  </button>
                  <a
                    href="https://cdn.tmi.yokogawa.com/1/6218/files/IMGS210-01EN.pdf#page=135"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {zh ? "官方手冊 · ESC / LOCAL" : "Manual · ESC / LOCAL"} ↗
                  </a>
                </div>
                <small>
                  {zh
                    ? "此按鈕只模擬控制模式，不連接儀器或軟體。"
                    : "This button simulates control mode only; it connects to no instrument or software."}
                </small>
              </section>
            )}
            {selected === "dc" && <Status note={note} locale={l} />}
            {selected === "dc" && dc.rangeAccident && (
              <div className="gs200-accident-alert" role="alert">
                <span className="studio-kicker">
                  RANGE ACCIDENT / LOCAL DEMONSTRATION
                </span>
                <h3>
                  {zh
                    ? "設定值突然歸零。注意反衝電壓。"
                    : "Abrupt zero. Watch for induced voltage."}
                </h3>
                <div className="gs200-accident-values">
                  <span>
                    140.330 <small>mA</small>
                  </span>
                  <b>→</b>
                  <span>
                    0.000 <small>mA</small>
                  </span>
                </div>
                <p>
                  {zh
                    ? "誤按 RANGE ▼：200 mA → 100 mA。原設定超過新檔的 120 mA 最大值，來源設定值瞬間歸零。若線圈實際電流隨之快速下降，會產生自感電壓；下方圖表可比較不同下降時間的反衝量級。"
                    : "RANGE down: 200 mA → 100 mA. The previous setpoint exceeds the new range’s 120 mA maximum and instantly becomes zero in the demonstration. Sudden current change through an inductive load can produce a large induced voltage."}
                </p>
                <strong>
                  {zh
                    ? "實機勿重現：逐步降至 0 → OUTPUT OFF → 再換 Range。"
                    : "Do not reproduce on hardware: ramp to zero → OUTPUT OFF → change Range."}
                </strong>
                <button
                  onClick={() => dispatchDc({ type: "output" })}
                  disabled={!dc.output}
                >
                  {zh ? "在零電流關閉 OUTPUT" : "Disable OUTPUT at zero"}
                </button>
              </div>
            )}
            {selected === "quantum" && (
              <div className="studio-hotspots">
                {hotspots.map((text, i) => (
                  <button key={text} onClick={() => hotspot(i)}>
                    <span>{"0" + (i + 1)}</span>
                    {text}
                  </button>
                ))}
              </div>
            )}
          </div>
          {selected !== "vna" && (
            <div className="studio-interactive">
              <div className="studio-interactive__top">
                <span>
                  {selected === "dc"
                    ? zh
                      ? "反衝電壓圖解"
                      : "Flyback voltage explorer"
                    : zh
                      ? "操作面板"
                      : "Interactive controls"}
                </span>
                <button onClick={reset}>
                  {zh ? "重設這台練習" : "Reset this trainer"}
                </button>
              </div>
              {selected === "dc" ? (
                <BackEmfPanel locale={l} />
              ) : (
                <QuantumPanel
                  key={quantumRevision}
                  state={quantum}
                  dispatch={dispatchQuantum}
                  locale={l}
                  performRef={quantumPerform}
                />
              )}
              {selected !== "dc" && <Status note={note} locale={l} />}
            </div>
          )}
        </section>
        {selected === "dc" && (
          <aside
            className="studio-guide"
            aria-label={zh ? "操作指南" : "Practice guide"}
          >
            <div className="studio-guide__intro">
              <span className="studio-kicker">FIELD GUIDE / {data.tag}</span>
              <h2>{local(data.name, l)}</h2>
              <p>{local(data.intro, l)}</p>
              <div className="studio-progress">
                <div>
                  <i style={{ width: (count / list.length) * 100 + "%" }} />
                </div>
                <span>
                  {count} / {list.length}{" "}
                  {zh ? "已標記練習" : "marked practiced"}
                </span>
              </div>
            </div>
            <div className="studio-lesson-list">
              {list.map((item, i) => (
                <button
                  key={i}
                  aria-current={index === i ? "step" : undefined}
                  onClick={() => setLesson(i)}
                >
                  <span>
                    {completed.includes(progressPrefix + "-" + i)
                      ? "✓"
                      : "0" + (i + 1)}
                  </span>
                  <b>{local(item.title, l)}</b>
                  <Icon name="arrow" />
                </button>
              ))}
            </div>
            <article className="studio-lesson">
              <span className="studio-kicker">STEP {"0" + (index + 1)}</span>
              <h3>{local(lesson.title, l)}</h3>
              <p>{local(lesson.text, l)}</p>
              <div className="studio-task">
                <span>{zh ? "現在試試" : "TRY THIS"}</span>
                <p>{local(lesson.action, l)}</p>
              </div>
              <a
                href={lesson.source}
                target="_blank"
                rel="noopener noreferrer"
                className="studio-source"
              >
                {zh ? "原廠說明書" : "Manufacturer manual"}{" "}
                <span>{lesson.section}</span>
                <Icon name="arrow" />
              </a>
              <button
                className={
                  "studio-complete" +
                  (completed.includes(progressPrefix + "-" + index)
                    ? " is-done"
                    : "")
                }
                aria-pressed={completed.includes(progressPrefix + "-" + index)}
                onClick={toggleComplete}
              >
                {completed.includes(progressPrefix + "-" + index)
                  ? zh
                    ? "已標記完成 ✓"
                    : "Marked practiced ✓"
                  : zh
                    ? "我已完成這項練習"
                    : "I have practiced this step"}
              </button>
              <div className="studio-lesson-nav">
                <button
                  disabled={index === 0}
                  onClick={() => setLesson(index - 1)}
                >
                  ← {zh ? "上一項" : "Previous"}
                </button>
                <button
                  disabled={index === list.length - 1}
                  onClick={() => setLesson(index + 1)}
                >
                  {zh ? "下一項" : "Next"} →
                </button>
              </div>
            </article>
            <div className="studio-scope">
              <span className="studio-kicker">
                {zh ? "本版涵蓋" : "THIS EDITION"}
              </span>
              <p>
                {selected === "dc"
                  ? zh
                    ? "來源模式、Range、LIMIT、升降值與安全開關順序。未模擬 PROGRAM 或 MON 選配。"
                    : "Source modes, range, compliance, adjustment and lab output sequence. PROGRAM and optional MON are not simulated."
                  : zh
                    ? "主要 LabOne 新手流程。進階 SeqC、command table、feedback 與真實權重另待後續。"
                    : "Core LabOne beginner workflows. Advanced SeqC, command tables, feedback and measured weights remain future work."}
              </p>
              <p>
                {zh
                  ? "原廠功能摘要與實驗室指定規範分開標示。正式上機仍以現場設備、負載與指導者要求為準。"
                  : "Manufacturer features and supplied lab protocol are distinguished. Actual operation follows the installed equipment, load and supervisor's requirements."}
              </p>
              <a href={data.manual} target="_blank" rel="noopener noreferrer">
                {zh ? "開啟完整官方手冊" : "Open complete official manual"} ↗
              </a>
            </div>
          </aside>
        )}
      </div>
      <InstrumentTroubleshooting instrument={selected} locale={l} />
    </main>
  );
}
