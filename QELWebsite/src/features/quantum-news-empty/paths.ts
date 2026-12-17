export function wavePath(
  start: number,
  end: number,
  y: number,
  amplitude: number,
  phase = 0,
  envelope: (u: number) => number = () => 1,
) {
  return Array.from({ length: 181 }, (_, i) => {
    const u = i / 180,
      x = start + (end - start) * u;
    return `${i ? "L" : "M"}${x.toFixed(3)},${(y - amplitude * envelope(u) * Math.sin(u * Math.PI * 8 + phase)).toFixed(3)}`;
  }).join(" ");
}
export function gaussianPath(
  left: number,
  right: number,
  base: number,
  width: number,
  height = 105,
) {
  return Array.from({ length: 161 }, (_, i) => {
    const u = i / 160,
      x = -3 + 6 * u;
    return `${i ? "L" : "M"}${(left + (right - left) * u).toFixed(3)},${(base - height * Math.exp((-x * x) / (2 * width * width))).toFixed(3)}`;
  }).join(" ");
}
