/** Flat ribbon geometry shared by Enti and its cool-down scene. */
export type Pt = [number, number];
export interface Segment {
  shape: string;
  spine: string;
  sparks: Pt[];
}

/**
 * Flat ribbon along a centre line: the width changes along its length, so the
 * band looks twisted (thin) and open (wide) like the turnaround sheet.
 */
export function strip(points: Pt[], width: (t: number) => number): Segment {
  const n = points.length - 1;
  const left: Pt[] = [];
  const right: Pt[] = [];
  points.forEach(([x, y], i) => {
    const [ax, ay] = points[Math.max(0, i - 1)]!;
    const [bx, by] = points[Math.min(n, i + 1)]!;
    const len = Math.hypot(bx - ax, by - ay) || 1;
    const nx = -(by - ay) / len;
    const ny = (bx - ax) / len;
    const w = width(i / n) / 2;
    left.push([x + nx * w, y + ny * w]);
    right.push([x - nx * w, y - ny * w]);
  });
  const f = ([x, y]: Pt) => `${x.toFixed(1)} ${y.toFixed(1)}`;
  return {
    shape: `M${left.map(f).join("L")}L${right.reverse().map(f).join("L")}Z`,
    spine: `M${points.map(f).join("L")}`,
    sparks: [0.3, 0.62].map((t) => points[Math.round(t * n)]!),
  };
}

/** Sample a chain of cubic Bézier segments [p0, c1, c2, p1, c1, c2, p2 …]. */
export function sampleCurve(points: Pt[], perSegment = 18): Pt[] {
  const out: Pt[] = [];
  for (let s = 0; s + 3 < points.length; s += 3) {
    const [a, b, c, d] = [
      points[s]!,
      points[s + 1]!,
      points[s + 2]!,
      points[s + 3]!,
    ];
    for (let i = s === 0 ? 0 : 1; i <= perSegment; i++) {
      const t = i / perSegment;
      const u = 1 - t;
      out.push([
        u * u * u * a[0] +
          3 * u * u * t * b[0] +
          3 * u * t * t * c[0] +
          t * t * t * d[0],
        u * u * u * a[1] +
          3 * u * u * t * b[1] +
          3 * u * t * t * c[1] +
          t * t * t * d[1],
      ]);
    }
  }
  return out;
}
