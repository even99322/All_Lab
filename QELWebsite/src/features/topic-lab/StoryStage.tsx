// Generic storyboard: numbered steps, a scene, a parameter slider, and the
// step's text + formulas beside it. The scene is supplied by each topic.
import { useState, type ReactNode } from "react";
import { useI18n } from "../../i18n/useI18n";
import { PhysicsSlider } from "../physics-lab/controls";
import { Formula } from "../ep-lab/Formula";
import type { Copy } from "./TopicShell";

export type StoryStep<P> = Readonly<{
  id: string;
  params: P;
  title: Copy;
  body: Copy;
  tex: readonly string[];
  note?: Copy;
}>;

export function StoryStage<P>({
  heading,
  steps,
  slider,
  renderScene,
  readouts,
  status,
  extraControls,
  disclaimer,
}: {
  heading: Copy;
  steps: readonly StoryStep<P>[];
  slider: Readonly<{
    label: Copy;
    unit?: string;
    min: number;
    max: number;
    step: number;
    get: (p: P) => number;
    set: (p: P, value: number) => P;
  }>;
  renderScene: (params: P, playing: boolean) => ReactNode;
  readouts: (params: P) => readonly (readonly [string, string])[];
  status?: (params: P) => { tone: string; text: string };
  extraControls?: (params: P, setParams: (p: P) => void) => ReactNode;
  disclaimer: Copy;
}) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const [step, setStep] = useState(0);
  const [custom, setCustom] = useState<P | null>(null);
  const [playing, setPlaying] = useState(true);
  const params = custom ?? steps[step]!.params;
  const shown = steps[step]!;
  const pick = (i: number) => {
    setCustom(null);
    setStep((i + steps.length) % steps.length);
  };
  const st = status?.(params);
  return (
    <section className="ep-animation" aria-labelledby="topic-animation-title">
      <header className="ep-section-head">
        <p className="ep-eyebrow">{zh ? "看懂原理" : "Understand"}</p>
        <h3 id="topic-animation-title">{zh ? heading[1] : heading[0]}</h3>
      </header>
      <ol className="ep-steps" aria-label={zh ? "動畫步驟" : "Animation steps"}>
        {steps.map((s, i) => (
          <li key={s.id}>
            <button
              type="button"
              aria-pressed={custom === null && step === i}
              onClick={() => pick(i)}
            >
              <small>{String(i + 1).padStart(2, "0")}</small>
              <span>{zh ? s.title[1] : s.title[0]}</span>
            </button>
          </li>
        ))}
      </ol>
      <div className="ep-stage">
        <div className="ep-stage-scene">{renderScene(params, playing)}</div>
        <div className="ep-stage-side">
          <div className="ep-stage-visual">
            <div className="ep-controls">
              <button type="button" onClick={() => pick(step - 1)}>
                {zh ? "上一步" : "Previous"}
              </button>
              <button
                type="button"
                aria-pressed={!playing}
                onClick={() => setPlaying((p) => !p)}
              >
                {playing ? (zh ? "暫停" : "Pause") : zh ? "播放" : "Play"}
              </button>
              <button type="button" onClick={() => pick(step + 1)}>
                {zh ? "下一步" : "Next"}
              </button>
              {extraControls?.(params, (p) => setCustom(p))}
            </div>
            <PhysicsSlider
              label={zh ? slider.label[1] : slider.label[0]}
              unit={slider.unit}
              value={Number(slider.get(params).toFixed(3))}
              min={slider.min}
              max={slider.max}
              step={slider.step}
              onChange={(v) => setCustom(slider.set(params, v))}
            />
            <dl className="ep-readouts">
              {readouts(params).map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
            {st && (
              <p className="ep-phase" data-phase={st.tone}>
                {st.text}
              </p>
            )}
          </div>
          <aside className="ep-stage-text" aria-live="polite">
            {custom !== null && (
              <p className="ep-note">
                {zh
                  ? "你已調整參數；文字仍顯示目前步驟。"
                  : "You changed a parameter; the text still describes this step."}
              </p>
            )}
            <h4>{zh ? shown.title[1] : shown.title[0]}</h4>
            <p>{zh ? shown.body[1] : shown.body[0]}</p>
            <div className="ep-step-formulas">
              {shown.tex.map((tex) => (
                <Formula key={tex} tex={tex} display />
              ))}
            </div>
            {shown.note && (
              <p className="ep-note">{zh ? shown.note[1] : shown.note[0]}</p>
            )}
          </aside>
        </div>
      </div>
      <p className="ep-disclaimer">{zh ? disclaimer[1] : disclaimer[0]}</p>
    </section>
  );
}
