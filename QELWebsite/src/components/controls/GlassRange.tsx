import {
  useEffect,
  useState,
  type CSSProperties,
  type InputHTMLAttributes,
} from "react";
import "./glass-range.css";

type Props = Omit<
  InputHTMLAttributes<HTMLInputElement>,
  "type" | "defaultValue"
> & {
  value: number;
};

/** Native range behavior; a pointer-transparent lens is visible only while held. */
export function GlassRange({
  value,
  min = 0,
  max = 100,
  disabled,
  onPointerDown,
  onKeyDown,
  onKeyUp,
  onBlur,
  ...props
}: Props) {
  const [held, setHeld] = useState(false);
  useEffect(() => {
    if (!held) return;
    const release = () => setHeld(false);
    const visibility = () => {
      if (document.hidden) release();
    };
    window.addEventListener("pointerup", release);
    window.addEventListener("pointercancel", release);
    window.addEventListener("blur", release);
    document.addEventListener("visibilitychange", visibility);
    return () => {
      window.removeEventListener("pointerup", release);
      window.removeEventListener("pointercancel", release);
      window.removeEventListener("blur", release);
      document.removeEventListener("visibilitychange", visibility);
    };
  }, [held]);
  const low = Number(min),
    high = Number(max);
  const progress =
    high > low ? Math.max(0, Math.min(1, (value - low) / (high - low))) : 0;
  return (
    <span
      className="qel-range"
      data-held={held && !disabled}
      style={
        {
          "--range-progress": `${progress * 100}%`,
          "--range-inset": `${8 - 16 * progress}px`,
        } as CSSProperties
      }
    >
      <input
        {...props}
        type="range"
        value={value}
        min={min}
        max={max}
        disabled={disabled}
        onPointerDown={(event) => {
          onPointerDown?.(event);
          if (!event.defaultPrevented && !disabled && event.button === 0)
            setHeld(true);
        }}
        onKeyDown={(event) => {
          onKeyDown?.(event);
          if (
            !event.defaultPrevented &&
            [
              "ArrowLeft",
              "ArrowRight",
              "ArrowUp",
              "ArrowDown",
              "Home",
              "End",
              "PageUp",
              "PageDown",
            ].includes(event.key)
          )
            setHeld(true);
        }}
        onKeyUp={(event) => {
          setHeld(false);
          onKeyUp?.(event);
        }}
        onBlur={(event) => {
          setHeld(false);
          onBlur?.(event);
        }}
      />
      <span className="qel-range__rail" aria-hidden="true" />
      <span className="qel-range__lens" aria-hidden="true" />
    </span>
  );
}
