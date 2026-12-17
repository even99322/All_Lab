import { describe, expect, it } from "vitest";
import {
  autoScales,
  defaultScales,
  displayPoints,
  plotBox,
  compactPlotBox,
  polarCoordinates,
  type Series,
  type TraceFormat,
} from "./traceData";
const series = (
  format: TraceFormat,
  values: number[],
  id = 1,
  visible = true,
): Series => ({
  id,
  format,
  source: "live",
  visible,
  points: displayPoints(
    values.map((value, index) => ({
      frequency: 5 + index * 0.01,
      db: format === "db" ? value : -6.020599913,
      phase: format === "db" ? 0 : value,
    })),
    format,
  ),
});
describe("mixed-format trace coordinates and scales", () => {
  it("retains centered equal-aspect Polar in the compact mobile layout", () => {
    const zero = polarCoordinates(0, 0, 1, compactPlotBox);
    const real = polarCoordinates(0.5, 0, 1, compactPlotBox),
      imaginary = polarCoordinates(0, 0.5, 1, compactPlotBox);
    expect(zero).toEqual({ x: 270, y: 202 });
    expect(real.x - zero.x).toBe(zero.y - imaginary.y);
  });
  it("unwraps phase crossings while retaining order and magnitude", () => {
    const points = displayPoints(
      [
        { frequency: 5, db: -10, phase: 170 },
        { frequency: 5.01, db: -20, phase: -170 },
        { frequency: 5.02, db: -30, phase: -150 },
      ],
      "unwrap",
    );
    expect(points.map((p) => p.value)).toEqual([170, 190, 210]);
    expect(points.map((p) => p.db)).toEqual([-10, -20, -30]);
  });
  it("uses linear magnitude and real/imaginary axes for Polar", () => {
    const point = displayPoints(
      [{ frequency: 5, db: 20 * Math.log10(0.5), phase: 90 }],
      "polar",
    )[0]!;
    expect(point.re).toBeCloseTo(0, 10);
    expect(point.im).toBeCloseTo(0.5, 10);
  });
  it("keeps Polar zero at the plot center with equal pixel scales and an upward positive imaginary axis", () => {
    const center = polarCoordinates(0, 0, 1),
      re = polarCoordinates(0.5, 0, 1),
      im = polarCoordinates(0, 0.5, 1);
    expect(center).toEqual({
      x: plotBox.left + plotBox.plotWidth / 2,
      y: plotBox.top + plotBox.plotHeight / 2,
    });
    expect(re.x - center.x).toBeCloseTo(center.y - im.y);
    expect(polarCoordinates(0, 0, 3)).toEqual(center);
  });
  it("autoscales visible formats separately, includes deep dips and keeps Polar bounds symmetric", () => {
    const scales = autoScales(
      [
        series("db", [-80, -1]),
        series("phase", [170, -170]),
        series("unwrap", [170, -170, -150]),
        series("polar", [0, 90]),
      ],
      5,
      5.02,
    );
    expect(scales.db.min).toBeLessThan(-80);
    expect(scales.db.max).toBeGreaterThan(-1);
    expect(scales.phase.min).toBeLessThan(-170);
    expect(scales.unwrap.max).toBeGreaterThan(210);
    expect(scales.polar.min).toBe(-scales.polar.max);
    expect(scales.polar.max).toBeGreaterThan(0.5);
  });
  it("excludes hidden/out-of-window samples and handles flat or empty data", () => {
    const before = defaultScales();
    expect(autoScales([], 5, 5.1, before)).toEqual(before);
    const scales = autoScales(
      [
        series("db", [-10, -10]),
        series("db", [-80, -80], 2, false),
        series("db", [-1000], 3),
      ],
      5.01,
      5.02,
    );
    expect(scales.db.min).toBeGreaterThan(-11);
    expect(scales.db.min).toBeLessThan(-10);
    expect(scales.db.max).toBeGreaterThan(-10);
  });
});
