import type { VnaState } from "./state";
import type { ZnaUi } from "./znaControls";
import {
  traceData,
  traceValue,
  formatLabel,
  circularFormat,
  traceFormats,
} from "./vnaTraceData";
import type { ZnaTrace } from "./vnaTraceData";
export const traceHeaders = (ui: ZnaUi) =>
  ui.traces.map((trace, i) => ({
    trace,
    x: 109 + (i % 2) * 269,
    y: 90 + Math.floor(i / 2) * 20,
    w: 266,
    h: 18,
  }));
type Box = { x: number; y: number; w: number; h: number };
export function drawTraceWorkspace(
  c: CanvasRenderingContext2D,
  s: VnaState,
  ui: ZnaUi,
) {
  const text = (
    value: string,
    x: number,
    y: number,
    size = 10,
    color = "#bfd3d4",
    align: CanvasTextAlign = "left",
  ) => {
    c.font = `${size}px Arial, sans-serif`;
    c.fillStyle = color;
    c.textAlign = align;
    c.fillText(value, x, y);
  };
  const rect = (b: Box, color: string) => {
    c.fillStyle = color;
    c.fillRect(b.x, b.y, b.w, b.h);
  };
  traceHeaders(ui).forEach(({ trace: t, x, y, w, h }) => {
    rect({ x, y, w, h }, t.id === ui.activeTrace ? "#28495b" : "#17343e");
    rect({ x, y, w: 4, h }, t.visible ? t.color : "#47595d");
    text(
      `${t.name} ${t.parameter}  ${formatLabel(t.format)}${t.memory ? " +M" : ""}`,
      x + 9,
      y + 12,
      10,
      t.visible ? t.color : "#73878c",
    );
    text(t.visible ? "●" : "○", x + w - 12, y + 12, 9, t.color);
  });
  const top = 94 + Math.ceil(ui.traces.length / 2) * 20;
  const box: Box = { x: 109, y: top, w: 536, h: 510 - top };
  const visible = ui.traces.filter((t) => t.visible),
    cart = visible.filter((t) => !circularFormat(t.format)),
    complex = visible.filter((t) => circularFormat(t.format));
  const groups: { items: ZnaTrace[]; box: Box; complex: boolean }[] =
    cart.length && complex.length
      ? [
          { items: cart, box: { ...box, w: 258 }, complex: false },
          { items: complex, box: { ...box, x: 388, w: 257 }, complex: true },
        ]
      : [
          {
            items: complex.length ? complex : cart,
            box,
            complex: complex.length > 0,
          },
        ];
  groups.forEach(({ items, box: b, complex: isComplex }) => {
    const active = items.find((t) => t.id === ui.activeTrace) ?? items[0];
    if (!active) return;
    c.save();
    c.strokeStyle = "#375862";
    c.lineWidth = 0.65;
    const cx = b.x + b.w / 2,
      cy = b.y + b.h / 2,
      r = Math.min(b.w, b.h) / 2 - 12;
    if (isComplex) {
      c.beginPath();
      c.arc(cx, cy, r, 0, Math.PI * 2);
      c.stroke();
      c.save();
      c.beginPath();
      c.arc(cx, cy, r, 0, Math.PI * 2);
      c.clip();
      if (active.format === "smith") {
        for (const resistance of [0.2, 0.5, 1, 2, 5]) {
          c.beginPath();
          c.arc(
            cx + (resistance / (1 + resistance)) * r,
            cy,
            r / (1 + resistance),
            0,
            Math.PI * 2,
          );
          c.stroke();
        }
        for (const reactance of [0.2, 0.5, 1, 2, 5, -0.2, -0.5, -1, -2, -5]) {
          c.beginPath();
          for (let i = 0; i <= 140; i++) {
            const resistance = (50 * i) / 140;
            const den = (resistance + 1) ** 2 + reactance ** 2;
            const re = (resistance ** 2 + reactance ** 2 - 1) / den,
              im = (2 * reactance) / den;
            const x = cx + re * r,
              y = cy - im * r;
            if (i) c.lineTo(x, y);
            else c.moveTo(x, y);
          }
          c.stroke();
        }
        c.beginPath();
        c.moveTo(cx - r, cy);
        c.lineTo(cx + r, cy);
        c.stroke();
      } else {
        for (const radius of [0.25, 0.5, 0.75]) {
          c.beginPath();
          c.arc(cx, cy, r * radius, 0, Math.PI * 2);
          c.stroke();
        }
        for (let i = 0; i < 8; i++) {
          const angle = (i * Math.PI) / 4;
          c.beginPath();
          c.moveTo(cx, cy);
          c.lineTo(cx + Math.cos(angle) * r, cy - Math.sin(angle) * r);
          c.stroke();
        }
      }
      c.restore();
      text(
        active.format === "smith"
          ? active.parameter[1] === active.parameter[2]
            ? "SMITH · Γ / Z₀"
            : "SMITH · complex " + active.parameter
          : "POLAR · |S| / ∠S",
        b.x + 8,
        b.y + 13,
        9,
        active.color,
      );
    } else {
      for (let i = 0; i <= 10; i++) {
        c.beginPath();
        c.moveTo(b.x + (i * b.w) / 10, b.y);
        c.lineTo(b.x + (i * b.w) / 10, b.y + b.h);
        c.stroke();
      }
      for (let i = 0; i <= 8; i++) {
        const y = b.y + (i * b.h) / 8;
        c.beginPath();
        c.moveTo(b.x, y);
        c.lineTo(b.x + b.w, y);
        c.stroke();
        text(
          Number(
            (active.reference + (1 - i) * active.division).toFixed(3),
          ).toString(),
          b.x - 4,
          y + 3,
          8,
          active.color,
          "right",
        );
      }
      text(
        `${active.name} · ${active.division} ${traceFormats.find((f) => f.id === active.format)!.unit}/Div · Ref ${active.reference}`,
        b.x + 5,
        b.y + 12,
        9,
        active.color,
      );
      const ref = b.y + b.h / 8;
      c.setLineDash([2, 3]);
      c.beginPath();
      c.moveTo(b.x, ref);
      c.lineTo(b.x + b.w, ref);
      c.stroke();
      c.setLineDash([]);
      c.fillStyle = active.color;
      c.beginPath();
      c.moveTo(b.x + b.w - 7, ref);
      c.lineTo(b.x + b.w, ref - 4);
      c.lineTo(b.x + b.w, ref + 4);
      c.closePath();
      c.fill();
    }
    const cfg = s.capture ?? s;
    items.forEach((t) => {
      for (const memory of [true, false]) {
        if (memory && !t.memory) continue;
        const data = traceData(t, s, ui.portDelays, ui.delayEnabled, memory);
        c.save();
        c.beginPath();
        if (isComplex) c.arc(cx, cy, r, 0, Math.PI * 2);
        else c.rect(b.x, b.y, b.w, b.h);
        c.clip();
        c.beginPath();
        let last: number | null = null;
        data.forEach((p, i) => {
          const v = traceValue(p, t.format);
          const x = isComplex
            ? cx + p.re * r
            : b.x +
              (((p.f - cfg.start) / (cfg.stop - cfg.start) - 0.5) *
                (ui.plotZoom ? 2 : 1) +
                0.5) *
                b.w;
          const y = isComplex
            ? cy - p.im * r
            : b.y + ((t.reference + t.division - v) / (8 * t.division)) * b.h;
          if (
            !i ||
            (t.format === "phase" && last !== null && Math.abs(v - last) > 180)
          )
            c.moveTo(x, y);
          else c.lineTo(x, y);
          last = v;
        });
        c.strokeStyle = t.color;
        c.lineWidth = t.id === ui.activeTrace ? 1.35 : 1;
        c.globalAlpha = memory ? 0.6 : 1;
        if (memory) c.setLineDash([4, 3]);
        c.stroke();
        c.restore();
      }
    });
    if (!isComplex && ui.limitOn && active.format === "log") {
      const y =
        b.y +
        ((active.reference + active.division - ui.limit) /
          (active.division * 8)) *
          b.h;
      c.setLineDash([6, 4]);
      c.strokeStyle = "#eec56b";
      c.beginPath();
      c.moveTo(b.x, y);
      c.lineTo(b.x + b.w, y);
      c.stroke();
      c.setLineDash([]);
    }
    if (!isComplex && ui.menu === "Marker") {
      const x = b.x + ((s.marker - cfg.start) / (cfg.stop - cfg.start)) * b.w;
      c.strokeStyle = "#e7e9ad";
      c.beginPath();
      c.moveTo(x, b.y);
      c.lineTo(x, b.y + b.h);
      c.stroke();
      text("M1", x + 3, b.y + 24, 9, "#e7e9ad");
    }
    c.restore();
  });
  if (!visible.length)
    text("All traces hidden", box.x + 150, box.y + 150, 16, "#809eaa");
  if (ui.plotZoom) text("GRAPH ZOOM ×2", box.x + 5, box.y + 25, 9);
  const cfg = s.capture ?? s;
  rect({ x: 108, y: 518, w: 537, h: 28 }, "#143339");
  rect({ x: 108, y: 518, w: 29, h: 28 }, "#248aa9");
  text("Ch1", 111, 533, 10);
  text(`Start ${cfg.start.toFixed(4)} GHz`, 142, 531, 11);
  text(`Stop ${cfg.stop.toFixed(4)} GHz`, 642, 532, 11, "#d8f3ef", "right");
  text(
    `Pwr ${cfg.power} dBm   BW ${cfg.bandwidth} Hz   ${s.capture ? "DEMO ACQUIRED" : "DEMO PREVIEW"}`,
    142,
    543,
    10,
  );
  text("NOT MEASURED DATA", 642, 543, 8, "#8dc2c2", "right");
}
