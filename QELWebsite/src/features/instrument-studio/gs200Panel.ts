import type { DcState } from "./state";
import { dcReadout } from "./state";
export type PanelKey = {
  id: string;
  label: string;
  x: number;
  y: number;
  w: number;
  h: number;
  blue?: boolean;
  round?: boolean;
};
export const panelKeys: PanelKey[] = [
  {
    id: "power",
    label: "POWER",
    x: 45,
    y: 204,
    w: 32,
    h: 32,
    blue: true,
    round: true,
  },
  { id: "esc", label: "ESC", x: 45, y: 151, w: 29, h: 17, blue: true },
  { id: "sign", label: "+/−", x: 96, y: 151, w: 29, h: 17, blue: true },
  { id: "numlock", label: "NUM LOCK", x: 95, y: 182, w: 28, h: 16 },
  ...Array.from({ length: 6 }, (_, i) => [
    {
      id: `up-${i}`,
      label: `${["1", "2", "3", "4", "5", "BS"][i]} ▲`,
      x: 134 + i * 30,
      y: 161,
      w: 17,
      h: 18,
      blue: true,
    },
    {
      id: `down-${i}`,
      label: `${["6", "7", "8", "9", "0", "."][i]} ▼`,
      x: 134 + i * 30,
      y: 183,
      w: 17,
      h: 18,
      blue: true,
    },
  ]).flat(),
  {
    id: "range-up",
    label: "RANGE ▲",
    x: 314,
    y: 161,
    w: 17,
    h: 18,
    blue: true,
  },
  {
    id: "range-down",
    label: "RANGE ▼",
    x: 314,
    y: 183,
    w: 17,
    h: 18,
    blue: true,
  },
  ...["utility", "setup", "limit", "measure"].map((id, i) => ({
    id,
    label: id.toUpperCase(),
    x: 157 + i * 48,
    y: 216,
    w: 31,
    h: 17,
  })),
  { id: "program", label: "PROGRAM", x: 351, y: 192, w: 31, h: 17 },
  { id: "step", label: "STEP", x: 393, y: 192, w: 31, h: 17 },
  { id: "hold", label: "HOLD", x: 351, y: 217, w: 31, h: 17 },
  { id: "run", label: "RUN", x: 393, y: 217, w: 31, h: 17 },
  {
    id: "output",
    label: "OUTPUT",
    x: 438,
    y: 64,
    w: 45,
    h: 24,
    blue: true,
    round: true,
  },
  { id: "V", label: "V", x: 443, y: 105, w: 29, h: 18, round: true },
  { id: "mV", label: "mV", x: 443, y: 139, w: 29, h: 18, round: true },
  { id: "mA", label: "mA", x: 443, y: 173, w: 29, h: 18, round: true },
  { id: "enter", label: "ENTER", x: 443, y: 207, w: 31, h: 18 },
];
export const panelTerminals = [
  { x: 495, y: 71, r: 11, red: true, label: "SENSE HI" },
  { x: 495, y: 120, r: 11, red: false, label: "SENSE LO" },
  { x: 552, y: 71, r: 15, red: true, label: "OUTPUT HI" },
  { x: 552, y: 120, r: 15, red: false, label: "OUTPUT LO" },
  { x: 552, y: 176, r: 11, red: false, label: "GUARD G" },
];
export const panelPoint = (
  x: number,
  y: number,
  z = 0.1,
): [number, number, number] => [(x - 300) / 50, (122 - y) / 50, z];
export function drawGs200(s: DcState, zh: boolean): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = 2400;
  canvas.height = 976;
  const c = canvas.getContext("2d")!;
  c.scale(4, 4);
  const text = (
    t: string,
    x: number,
    y: number,
    size = 7,
    color = "#182d40",
    align: CanvasTextAlign = "left",
    font = "Arial",
  ) => {
    c.fillStyle = color;
    c.font = `${size}px ${font}`;
    c.textAlign = align;
    c.fillText(t, x, y);
  };
  const rect = (
    x: number,
    y: number,
    w: number,
    h: number,
    r: number,
    fill: string,
    stroke?: string,
  ) => {
    c.beginPath();
    c.roundRect(x, y, w, h, r);
    c.fillStyle = fill;
    c.fill();
    if (stroke) {
      c.strokeStyle = stroke;
      c.lineWidth = 0.65;
      c.stroke();
    }
  };
  const triangle = (x: number, y: number, color: string, down = false) => {
    c.fillStyle = color;
    c.beginPath();
    c.moveTo(x, y + (down ? 4 : -4));
    c.lineTo(x - 5, y + (down ? -4 : 4));
    c.lineTo(x + 5, y + (down ? -4 : 4));
    c.closePath();
    c.fill();
  };
  const metal = c.createLinearGradient(0, 0, 0, 244);
  metal.addColorStop(0, "#dadbd6");
  metal.addColorStop(0.4, "#cbcfc9");
  metal.addColorStop(1, "#e6e5dd");
  c.fillStyle = metal;
  c.fillRect(0, 0, 600, 244);
  rect(4, 4, 592, 236, 4, "rgba(255,255,255,.03)", "#475a61");
  rect(9, 8, 581, 228, 3, "rgba(255,255,255,.03)", "#f6f6ea");
  text("YOKOGAWA", 26, 25, 18, "#1e3e5a");
  c.fillStyle = "#234863";
  c.beginPath();
  c.moveTo(161, 12);
  c.lineTo(170, 21);
  c.lineTo(161, 30);
  c.lineTo(152, 21);
  c.closePath();
  c.fill();
  text("GS200", 180, 20, 10);
  text("DC VOLTAGE/CURRENT SOURCE", 180, 29, 6.5);
  rect(24, 35, 379, 102, 1, "#587e9a");
  rect(28, 39, 371, 94, 0, "#030b0b", "#153039");
  const lamps = ["SAMPLE", "REPEAT", "STORE", "REMOTE", "ERROR"];
  lamps.forEach((v, i) => {
    const y = 50 + i * 17;
    c.beginPath();
    c.arc(37, y, 2.6, 0, Math.PI * 2);
    const error =
      (s.power &&
        i === 4 &&
        [
          "dcJumpBlocked",
          "rangeLocked",
          "dcCap",
          "rampDown",
          "invalidNumber",
          "zeroOnFirst",
        ].includes(s.note)) ||
      (s.power && i === 4 && s.rangeAccident);
    const remote = s.power && i === 3 && s.remote;
    c.fillStyle = error ? "#ff916a" : remote ? "#a6ef7e" : "#314239";
    c.fill();
    if (error || remote) {
      c.shadowBlur = 7;
      c.shadowColor = remote ? "#a6ef7e" : "#ff9468";
      c.fill();
      c.shadowBlur = 0;
    }
    text(v, 43, y + 2, 5.4, "#b7c7bf");
    if (i === 0) text("ERROR", 43, y + 8, 5.1, "#b7c7bf");
  });
  if (s.power) {
    const r = dcReadout(s);
    const fixed = s.mode === "voltage" && s.range < 1;
    text(
      `L: ${fixed ? "---" : s.limit} ${s.mode === "current" ? "V" : "mA"}`,
      214,
      60,
      12,
      "#85dcd9",
      "left",
      "monospace",
    );
    text("Steps:", 295, 55, 6, "#8fc9c9");
    text("Time:", 295, 63, 6, "#8fc9c9");
    text(
      `Rng: ${s.mode === "voltage" && s.range < 1 ? s.range * 1000 : s.range}${r.unit}`,
      295,
      72,
      6,
      "#8fc9c9",
    );
    c.shadowColor = "#62d7d9";
    c.shadowBlur = 3;
    const displayed =
      s.entry !== null
        ? s.entry || "0"
        : s.screen === "limit"
          ? String(s.limit)
          : r.value;
    text("+", 98, 104, 28, "#8de8e3", "left", "monospace");
    if (s.entry === null && s.screen === "source") {
      let digit = 0;
      for (const char of displayed) {
        if (char === ".")
          text(
            ".",
            119 + digit * 30,
            115,
            30,
            "#82e7e1",
            "center",
            "monospace",
          );
        else {
          text(
            char,
            134 + digit * 30,
            115,
            36,
            "#82e7e1",
            "center",
            "monospace",
          );
          digit++;
        }
      }
    } else
      text(
        displayed,
        126,
        115,
        Math.min(36, (180 / Math.max(1, displayed.length)) * 1.6),
        "#82e7e1",
        "left",
        "monospace",
      );
    text(
      s.screen === "limit" ? (s.mode === "current" ? "V" : "mA") : r.unit,
      369,
      115,
      22,
      "#82e7e1",
      "right",
      "monospace",
    );
    c.shadowBlur = 0;
    if (s.screen !== "source" && s.screen !== "limit") {
      rect(83, 77, 306, 52, 0, "#041314");
      text(s.screen.toUpperCase(), 100, 94, 12, "#82e7e1");
      text(
        s.screen === "measure"
          ? "/MON option — reference only"
          : s.screen === "program"
            ? "PROGRAM / HOLD / STEP / RUN"
            : s.screen === "utility"
              ? "Wire: 2W / 4W   ·   Local sense"
              : "Source configuration",
        100,
        111,
        9,
        "#85c6c5",
      );
    }
    if (s.screen === "limit") text("LIMIT", 94, 62, 9, "#a6efea");
  }
  rect(24, 138, 302, 60, 0, "#7395af");
  text("LOCAL", 45, 140, 5.5, "#152d40", "center");
  text("POWER", 45, 180, 9, "#1c3d54", "center");
  text("○  −  I", 45, 230, 6.5, "#193f56", "center");
  ["1", "2", "3", "4", "5", "BS", "RANGE"].forEach((t, i) =>
    text(t, 134 + i * 30, 146, t === "RANGE" ? 5.4 : 6.2, "#122d42", "center"),
  );
  ["6", "7", "8", "9", "0", "."].forEach((t, i) =>
    text(t, 134 + i * 30, 200, 6.2, "#122d42", "center"),
  );
  c.strokeStyle = "#516a7c";
  c.lineWidth = 0.65;
  c.beginPath();
  c.moveTo(332, 180);
  c.lineTo(407, 180);
  c.lineTo(407, 233);
  c.lineTo(332, 233);
  c.stroke();
  text("END", 347, 177, 5);
  text("↗", 393, 177, 10);
  text("DEL", 347, 205, 5);
  rect(333, 228, 75, 7, 0, "#769ab5");
  text("PROGRAM", 370, 234, 5.4, "#eef2f0", "center");
  c.beginPath();
  c.moveTo(469, 42);
  c.lineTo(469, 227);
  c.stroke();
  text("SRQ", 443, 192, 5.5, "#1e3448", "center");
  panelKeys.forEach((k) => {
    const x = k.x - k.w / 2,
      y = k.y - k.h / 2;
    rect(x - 1, y + 1, k.w + 2, k.h + 2, k.round ? k.h / 2 : 2, "#8a9695");
    const grad = c.createLinearGradient(0, y, 0, y + k.h);
    grad.addColorStop(0, k.blue ? "#7facc8" : "#eeeeea");
    grad.addColorStop(0.5, k.blue ? "#3c81ad" : "#d0d4cf");
    grad.addColorStop(1, k.blue ? "#1d597e" : "#adb6b1");
    c.beginPath();
    c.roundRect(
      x,
      y,
      k.w,
      k.h,
      k.round
        ? k.h / 2
        : k.id.startsWith("up-") || k.id.startsWith("down-")
          ? 7
          : 2,
    );
    c.fillStyle = grad;
    c.fill();
    c.strokeStyle = k.blue ? "#284f67" : "#8c9a98";
    c.lineWidth = 0.7;
    c.stroke();
    if (
      k.id.startsWith("up-") ||
      k.id.startsWith("down-") ||
      k.id.startsWith("range-")
    ) {
      triangle(
        k.x,
        k.y,
        "#e6f1f1",
        k.id.startsWith("down") || k.id.endsWith("down"),
      );
      if (k.id.startsWith("range")) {
        c.strokeStyle = "#a9c3d3";
        c.stroke();
      }
    } else if (k.id !== "power") {
      const label = k.id === "numlock" ? "NUM" : k.label;
      text(
        label,
        k.x,
        k.y + (k.id === "numlock" ? -1 : 2.1),
        k.id === "output" ? 7 : k.id === "esc" ? 8 : 5.8,
        k.id === "esc" || k.id === "sign" ? "#effaff" : "#173043",
        "center",
      );
      if (k.id === "numlock")
        text("LOCK", k.x, k.y + 5, 5.5, "#173043", "center");
    }
    const illuminated =
      s.power &&
      ((k.id === "output" && s.output) || (k.id === "numlock" && s.numLock));
    if (illuminated) {
      c.strokeStyle = "#67f5df";
      c.lineWidth = 1.3;
      c.stroke();
    }
  });
  text("SENSE", 495, 47, 6, "#122e40", "center");
  text("OUTPUT", 552, 47, 6, "#122e40", "center");
  text("Hi", 514, 74, 7);
  text("Lo", 514, 123, 7);
  text("32V", 482, 94, 5);
  text("MAX", 482, 100, 5);
  text("0.5V MAX", 518, 97, 5, "#1c3040", "center");
  text("32V", 575, 94, 5, "#1c3040", "center");
  text("200mA MAX", 560, 102, 5);
  text("42V", 564, 144, 5);
  text("10mA PEAK", 552, 151, 5);
  text("G", 528, 177, 8);
  const warning = (x: number, y: number) => {
    triangle(x, y, "#e6b93e");
    text("!", x, y + 3, 8, "#24333a", "center");
    c.strokeStyle = "#433b21";
    c.stroke();
  };
  warning(495, 153);
  warning(495, 218);
  text("G TERM 250V PEAK TO ⏚", 507, 222, 6);
  // Front hardware carries its printed rings as well as real 3D recesses.
  panelTerminals.forEach((t) => {
    c.beginPath();
    c.arc(t.x, t.y, t.r + 1, 0, Math.PI * 2);
    c.fillStyle = "#59636b";
    c.fill();
    c.beginPath();
    c.arc(t.x, t.y, t.r, 0, Math.PI * 2);
    c.fillStyle = t.red ? "#9b2430" : "#222627";
    c.fill();
    c.beginPath();
    c.arc(t.x, t.y, t.r * 0.65, 0, Math.PI * 2);
    c.fillStyle = "#05090b";
    c.fill();
  });
  // Source labels are recreated locally from the supplied photograph; no manual artwork is embedded.
  void zh;
  return canvas;
}
