import { useEffect, useRef, useState } from "react";
import Enti from "./art/Enti";
import Pola from "./art/Pola";
import Qubi from "./art/Qubi";
import Spin from "./art/Spin";
import { playCompanionExit } from "./exit";
import { LockScene } from "./LockScene";
import type { CompanionId } from "./manager";
import type { CompanionState } from "./state";
import "./companion.css";
import "./companion-preview.css";

/**
 * TEMPORARY review page (private previews only). It is compiled in only when
 * VITE_COMPANION_PREVIEW=1 or in dev, so public releases never contain it.
 */
const cast: { id: CompanionId; name: string; Art: typeof Qubi }[] = [
  { id: "qubi", name: "Qubi 量子導航員", Art: Qubi },
  { id: "pola", name: "Pola 波動小精靈", Art: Pola },
  { id: "spin", name: "Spin 自旋雙子", Art: Spin },
  { id: "enti", name: "Enti 糾纏使者", Art: Enti },
];

const poses: [CompanionState, string][] = [
  ["idle", "待機"],
  ["account", "輸入帳號"],
  ["password", "隱藏密碼"],
  ["private", "顯示密碼"],
  ["waiting", "驗證中"],
  ["success", "登入成功"],
  ["failure", "登入失敗"],
  ["locked", "鎖定（20 秒示範）"],
];

export function CompanionPreviewPage() {
  const [pose, setPose] = useState<CompanionState>("idle");
  const [sweep, setSweep] = useState(false);
  const [replay, setReplay] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  // the lock demo runs a 20-second cool-down, then unties and starts again
  const DEMO = 20_000;
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    if (pose !== "locked") return;
    const start = Date.now();
    const timer = window.setInterval(
      () => setElapsed((Date.now() - start) % (DEMO + 1500)),
      250,
    );
    return () => window.clearInterval(timer);
  }, [pose, DEMO]);
  const demoLocked = pose === "locked" && elapsed < DEMO;
  const shownPose: CompanionState =
    pose === "locked" && !demoLocked ? "idle" : pose;
  const left = Math.ceil((DEMO - Math.min(elapsed, DEMO)) / 1000);

  // "look around": drive the same gaze variables the sign-in page uses
  useEffect(() => {
    const el = root.current;
    if (!el) return;
    if (!sweep) {
      el.style.setProperty("--perch-gaze-x", "0px");
      el.style.setProperty("--perch-turn", "0deg");
      return;
    }
    let t = 0;
    const timer = window.setInterval(() => {
      t += 0.08;
      const x = Math.sin(t);
      el.style.setProperty("--perch-gaze-x", `${x * 5}px`);
      el.style.setProperty("--perch-turn", `${x * 5}deg`);
    }, 50);
    return () => window.clearInterval(timer);
  }, [sweep]);

  return (
    <main className="page-main companion-preview" ref={root}>
      <header className="companion-preview__bar">
        <h1>量子夥伴預覽（臨時）</h1>
        <p>私人預覽專用，正式發布不會包含此頁。登入表單以示意卡片代替。</p>
        <div role="group" aria-label="狀態" className="companion-preview__row">
          {poses.map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={pose === value}
              onClick={() => {
                setElapsed(0);
                setPose(value);
              }}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="companion-preview__row">
          <button
            type="button"
            aria-pressed={sweep}
            onClick={() => setSweep((s) => !s)}
          >
            視線左右看
          </button>
          <button type="button" onClick={() => setReplay((n) => n + 1)}>
            重播進場
          </button>
        </div>
      </header>
      <div className="companion-preview__grid">
        {cast.map(({ id, name, Art }) => (
          <section key={id} className="companion-preview__card">
            <div className="companion-preview__head">
              <h2>{name}</h2>
              <button
                type="button"
                onClick={(event) => {
                  const stage = event.currentTarget
                    .closest(".companion-preview__card")
                    ?.querySelector<HTMLDivElement>(
                      ".companion-preview__stage",
                    );
                  if (stage) playCompanionExit(stage);
                }}
              >
                播放登入成功
              </button>
            </div>
            <div
              className="login-perch companion-preview__stage"
              data-companion={id}
              data-perch-placement="visible"
              data-companion-state={shownPose}
            >
              <div
                key={`b${replay}`}
                className="companion-layer companion-layer--back"
              >
                <div className="companion-arrival">
                  <Art layer="back" />
                </div>
              </div>
              <div className="companion-preview__panel" aria-hidden="true">
                <b>QEL</b>
                <span>登入實驗室工作區</span>
                <i data-lock-field="" />
                <i data-lock-field="" />
                <i className="is-button" data-lock-button="" />
              </div>
              <div
                key={`f${replay}`}
                className="companion-layer companion-layer--front"
              >
                <div className="companion-arrival">
                  <Art layer="front" />
                </div>
              </div>
              {demoLocked && (
                <LockScene
                  id={id}
                  progress={elapsed / DEMO}
                  countdown={`00:${String(left).padStart(2, "0")}`}
                />
              )}
            </div>
          </section>
        ))}
      </div>
    </main>
  );
}
