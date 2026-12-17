import { GlassRange } from "../../components/controls/GlassRange";
import { useId } from "react";
import "./physics.css";
export function PhysicsSlider({
  label,
  value,
  min,
  max,
  step,
  unit,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  unit?: string;
  onChange: (value: number) => void;
}) {
  const id = useId();
  return (
    <label className="phy-slider" htmlFor={id}>
      <span>
        {label}
        <output>
          {value.toFixed(step < 0.1 ? 2 : 1)} {unit}
        </output>
      </span>
      <GlassRange
        id={id}
        aria-label={label}

        value={value}
        min={min}
        max={max}
        step={step}
        onChange={(event) => onChange(Number(event.target.value))}
      />
    </label>
  );
}
