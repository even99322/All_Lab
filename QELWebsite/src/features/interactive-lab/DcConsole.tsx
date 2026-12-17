import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type CSSProperties,
} from "react";
import { Icon } from "../../components/primitives/Icon";
import { LabViewport } from "./LabViewport";
import { useI18n } from "../../i18n/useI18n";
import { drawGs200, panelKeys } from "../instrument-studio/gs200Panel";
import { messages } from "../instrument-studio/content";
import { dcMaximum, dcReadout, type DcState } from "../instrument-studio/state";
import { operateSource, type BiasChannel, type SourceAction } from "./model";

type FaceProps = {
  source: BiasChannel;
  index: number;
  act?: (action: SourceAction) => void;
  active?: boolean;
};
export function Gs200Face({ source, index, act, active = true }: FaceProps) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const { locale } = useI18n();
  const repeat = useRef<ReturnType<typeof setInterval> | null>(null);
  const delay = useRef<ReturnType<typeof setTimeout> | null>(null);
  const repeated = useRef(false);
  const perform = useRef(act);
  // Cache the engraved face; animate only its six small display digits.
  // The native high-resolution drawing allocates a canvas and must not run per ramp tick.
  const faceSignature = JSON.stringify({
    ...source,
    level: 0,
    target: 0,
    history: [],
    note: [
      "dcJumpBlocked",
      "rangeLocked",
      "dcCap",
      "rampDown",
      "invalidNumber",
      "zeroOnFirst",
    ].includes(source.note)
      ? source.note
      : "",
  });
  const digits = dcReadout(source).value;
  let place = 0;
  const displayDigits = Array.from(digits, (character, index) => ({
    character,
    index,
    x: character === "." ? 119 + place * 30 : 134 + place++ * 30,
  }));
  useEffect(() => {
    perform.current = act;
  }, [act]);
  const stop = useCallback(() => {
    if (delay.current) clearTimeout(delay.current);
    if (repeat.current) clearInterval(repeat.current);
    delay.current = repeat.current = null;
  }, []);
  useEffect(() => {
    if (!active) stop();
  }, [active, stop]);
  useEffect(() => {
    window.addEventListener("blur", stop);
    const hidden = () => {
      if (document.hidden) stop();
    };
    document.addEventListener("visibilitychange", hidden);
    return () => {
      stop();
      window.removeEventListener("blur", stop);
      document.removeEventListener("visibilitychange", hidden);
    };
  }, [stop]);
  useEffect(() => {
    if (
      !canvas.current ||
      typeof window.CanvasRenderingContext2D === "undefined"
    )
      return;
    const context = canvas.current.getContext("2d");
    if (!context) return;
    const panel = drawGs200(
      JSON.parse(faceSignature) as DcState,
      locale === "zh-TW",
    );
    context.drawImage(panel, 0, 0);
  }, [faceSignature, locale]);
  return (
    <div
      className={`il-gs-face${act ? " il-gs-face--interactive" : ""}`}
      data-dc-face={index + 1}
      data-mode={source.mode}
      data-range={source.range}
      data-limit={source.limit}
      data-level={source.level}
      data-target={source.target}
      data-note={source.note}
      data-power={source.power}
      data-remote={source.remote}
      data-output={source.output}
    >
      <canvas
        ref={canvas}
        width="2400"
        height="976"
        role="img"
        aria-label={`DC ${index + 1} · YOKOGAWA GS200`}
      />
      {source.power && source.screen === "source" && source.entry === null && (
        <svg className="il-gs-readout" viewBox="0 0 600 244" aria-hidden="true">
          <rect x="118" y="77" width="209" height="52" fill="#030b0b" />
          {displayDigits.map(({ character, index: digitIndex, x }) => (
            <text
              key={digitIndex}
              x={x}
              y="115"
              textAnchor="middle"
              fill="#82e7e1"
              fontFamily="monospace"
              fontSize={character === "." ? 30 : 36}
            >
              {character}
            </text>
          ))}
        </svg>
      )}
      {act &&
        panelKeys.map((key) => (
          <button
            type="button"
            key={key.id}
            className="il-gs-key"
            aria-label={`DC ${index + 1} ${key.label}`}
            title={key.label}
            style={{
              left: `${(key.x - key.w / 2) / 6}%`,
              top: `${(key.y - key.h / 2) / 2.44}%`,
              width: `${key.w / 6}%`,
              height: `${key.h / 2.44}%`,
            }}
            onClick={() => {
              if (repeated.current) {
                repeated.current = false;
                return;
              }
              act({ type: "key", value: key.id });
            }}
            onPointerDown={(event) => {
              if (
                !/^(up|down)-/.test(key.id) ||
                source.numLock ||
                source.screen !== "source"
              )
                return;
              event.currentTarget.setPointerCapture?.(event.pointerId);
              repeated.current = false;
              delay.current = setTimeout(() => {
                repeated.current = true;
                perform.current?.({ type: "key", value: key.id });
                repeat.current = setInterval(
                  () => perform.current?.({ type: "key", value: key.id }),
                  85,
                );
              }, 360);
            }}
            onPointerUp={stop}
            onPointerCancel={stop}
            onLostPointerCapture={stop}
            onBlur={stop}
          >
            <span className="sr-only">{key.label}</span>
          </button>
        ))}
    </div>
  );
}

export function DcConsole({
  active = true,
  source,
  index,
  select,
  act,
}: {
  active?: boolean;
  source: BiasChannel;
  index: number;
  select: (index: number) => void;
  act: (action: SourceAction, software?: boolean) => void;
}) {
  const { t, locale } = useI18n();
  const [target, setTarget] = useState(String(source.target));
  const [limit, setLimit] = useState(String(source.limit));
  const [ceiling, setCeiling] = useState(String(source.currentCeiling));
  const [enlarged, setEnlarged] = useState(false);
  const [zoomed, setZoomed] = useState(true);
  const closeExpanded = useCallback(() => setEnlarged(false), []);
  const [draftPair, setDraftPair] = useState(index);
  if (draftPair !== index) {
    setDraftPair(index);
    setTarget(String(source.target));
    setLimit(String(source.limit));
    setCeiling(String(source.currentCeiling));
  }
  const unit = source.mode === "current" ? "mA" : "V";
  const blocked = [
    "rampDown",
    "rangeLocked",
    "remoteLocked",
    "powerOff",
    "dcCap",
    "dcJumpBlocked",
    "invalidNumber",
    "zeroOnFirst",
    "fixedLimit",
  ].includes(source.note);
  const note = blocked ? messages[source.note]?.[locale] : null;
  const forward = (action: SourceAction) => {
    const next = operateSource(source, action);
    if (
      next.target !== source.target ||
      (action.type === "key" && action.value === "esc")
    )
      setTarget(String(next.target));
    if (next.limit !== source.limit) setLimit(String(next.limit));
    act(action);
  };
  const setting = (type: "target" | "limit" | "ceiling", value: string) => {
    if (!value.trim() || !Number.isFinite(Number(value))) return;
    act({ type, value: Number(value) }, true);
  };
  const readout = dcReadout(source as DcState);
  const content = (
    <>
      <div className="il-panel-heading">
        <div>
          <span className="il-kicker">YOKOGAWA / GS200</span>
          <h2>{t("lab.dcConsole")}</h2>
        </div>
        <div className="il-segment" role="group" aria-label={t("lab.chooseDc")}>
          {[0, 2].map((number) => (
            <button
              key={number}
              aria-pressed={number === index}
              onClick={() => select(number)}
            >
              DC {number + 1} + DC {number + 2}
            </button>
          ))}
        </div>
      </div>
      <div className="il-dc-console__body">
        <div className="il-dc-console__front">
          <div className="il-dc-caption">
            <span>
              DC {index + 1} + DC {index + 2} / YIG {Math.floor(index / 2) + 1}
            </span>
            <span className="il-small-chip">
              {source.remote ? "REMOTE" : "LOCAL"} · {readout.value}{" "}
              {readout.unit}
            </span>
          </div>
          <div className="il-face-scroll">
            <Gs200Face
              source={source}
              index={index}
              act={forward}
              active={active}
            />
          </div>
          {note && (
            <p className="il-dc-message" role="status">
              {note}
            </p>
          )}
          <div className="il-physical-actions">
            {[
              "power",
              "output",
              "esc",
              "limit",
              "numlock",
              "V",
              "mA",
              "enter",
            ].map((id) => (
              <button
                key={id}
                aria-label={`DC ${index + 1} ${id.toUpperCase()} ${t("lab.largeKey")}`}
                onClick={() => forward({ type: "key", value: id })}
              >
                {id.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
        <div className="il-dc-console__settings">
          <span className="il-kicker">{t("lab.softwareSettings")}</span>
          <button
            className="il-remote-demo"
            aria-pressed={source.remote}
            onClick={() => act({ type: "remote-demo" })}
          >
            {t("lab.remotePractice")}{" "}
            <span>{source.remote ? "REMOTE" : "LOCAL"}</span>
          </button>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              setting("target", target);
            }}
          >
            <label htmlFor="console-target">
              {t(source.mode === "current" ? "lab.target" : "lab.voltageValue")}{" "}
              / {unit}
            </label>
            <div className="il-setting-row">
              <input
                id="console-target"
                type="number"
                min="0"
                max={Math.min(
                  dcMaximum(source),
                  source.mode === "current" ? source.currentCeiling : 30,
                )}
                step={source.mode === "current" ? "0.001" : "0.01"}
                value={target}
                onChange={(event) => setTarget(event.target.value)}
              />
              <button type="submit">{t("lab.apply")}</button>
            </div>
          </form>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              setting("limit", limit);
            }}
          >
            <label htmlFor="console-limit">
              {t(
                source.mode === "current"
                  ? "lab.voltageLimit"
                  : "lab.currentLimit",
              )}{" "}
              / {source.mode === "current" ? "V" : "mA"}
            </label>
            <div className="il-setting-row">
              <input
                id="console-limit"
                type="number"
                min="1"
                max={source.mode === "current" ? 30 : source.currentCeiling}
                step="1"
                value={limit}
                onChange={(event) => setLimit(event.target.value)}
              />
              <button type="submit">{t("lab.confirmLimit")}</button>
            </div>
          </form>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              setting("ceiling", ceiling);
            }}
          >
            <label htmlFor="console-ceiling">
              {t("lab.labCurrentCap")} / mA
            </label>
            <div className="il-setting-row">
              <input
                id="console-ceiling"
                type="number"
                min="1"
                max="200"
                step="1"
                value={ceiling}
                onChange={(event) => setCeiling(event.target.value)}
              />
              <button type="submit">{t("lab.confirmLimit")}</button>
            </div>
          </form>
          <button
            className="il-zero-button"
            onClick={() => {
              setTarget("0");
              act({ type: "target", value: 0 }, true);
            }}
          >
            {t("lab.zero")}
          </button>
          {source.mode === "voltage" && (
            <p className="il-source__notice">{t("lab.voltageNoField")}</p>
          )}
        </div>
      </div>
    </>
  );
  return (
    <section
      id="lab-dc-console"
      className="il-glass il-dc-console"
      aria-label={t("lab.dcConsole")}
    >
      <div className="il-view-toggle">
        <button type="button" onClick={() => setEnlarged(true)}>
          <Icon name="maximize" />
          {t("lab.expandDc")}
        </button>
      </div>
      {enlarged ? (
        <LabViewport
          title={t("lab.dcConsole")}
          kind="dc"
          onClose={closeExpanded}
        >
          <div
            className="il-dc-zoom"
            role="group"
            aria-label={t("lab.panelSize")}
          >
            <button
              type="button"
              aria-pressed={!zoomed}
              onClick={() => setZoomed(false)}
            >
              {t("lab.fitPanel")}
            </button>
            <button
              type="button"
              aria-pressed={zoomed}
              onClick={() => setZoomed(true)}
            >
              {t("lab.largeKeys")}
            </button>
          </div>
          <div
            style={
              {
                "--il-expanded-face": zoomed ? "900px" : "0px",
              } as CSSProperties
            }
          >
            {content}
          </div>
        </LabViewport>
      ) : (
        content
      )}
    </section>
  );
}
