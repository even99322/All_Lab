import { znaSofttool, softtoolKeys } from "./znaSofttools";
import { traceFormats } from "./vnaTraceData";
import { drawTraceWorkspace } from "./znaTracePlot";
import {
  znaKeys,
  znaMenuItems,
  znaFieldValue,
  znaFieldUnit,
  znaToolbar,
} from "./znaControls";
import type { ZnaUi } from "./znaControls";
import type { VnaState } from "./state";
export const znaPoint = (
  x: number,
  y: number,
  z = 0.12,
): [number, number, number] => [(x - 600) / 100, (385 - y) / 100, z];
export function drawZna(s: VnaState, ui: ZnaUi) {
  const canvas = document.createElement("canvas");
  canvas.width = 2400;
  canvas.height = 1540;
  const c = canvas.getContext("2d")!;
  c.scale(2, 2);
  const rect = (x: number, y: number, w: number, h: number, color: string) => {
    c.fillStyle = color;
    c.fillRect(x, y, w, h);
  };
  const text = (
    value: string,
    x: number,
    y: number,
    size = 12,
    color = "#d8f3ef",
    align: CanvasTextAlign = "left",
  ) => {
    c.font = `${size}px Arial, sans-serif`;
    c.fillStyle = color;
    c.textAlign = align;
    c.fillText(value, x, y);
  };
  const gradient = c.createLinearGradient(0, 0, 0, 770);
  gradient.addColorStop(0, "#d4d4cd");
  gradient.addColorStop(0.5, "#b8bab6");
  gradient.addColorStop(1, "#e2e2d7");
  c.fillStyle = gradient;
  c.fillRect(0, 0, 1200, 770);
  rect(77, 11, 1091, 581, "#10161a");
  rect(93, 57, 716, 501, ui.power ? "#0b2429" : "#071014");
  rect(824, 58, 300, 501, ui.power ? "#123942" : "#071014");
  text("◇ ROHDE & SCHWARZ", 100, 36, 21, "#2c99c0");
  text("ZNA · Vector Network Analyzer", 378, 34, 14, "#e0e8e9");
  rect(982, 14, 167, 28, "#283638");
  text("10 MHz – 26.5 GHz", 1065, 33, 15, "#edf1ed", "center");
  if (ui.power) {
    rect(104, 59, 541, 27, "#273638");
    znaToolbar.forEach(([id], i) => {
      const x = 119 + i * 31,
        y = 72;
      c.save();
      c.translate(x, y);
      c.strokeStyle = id.includes("zoom") ? "#74bccc" : "#adbbb8";
      c.lineWidth = 1.4;
      c.beginPath();
      if (id === "tb-undo" || id === "tb-redo" || id === "tb-restart") {
        c.arc(0, 0, 7, 0.2, Math.PI * 1.6);
        c.moveTo(-7, -5);
        c.lineTo(-7, 1);
        c.lineTo(-2, -2);
      } else if (id.includes("zoom")) {
        c.arc(-2, -2, 5, 0, Math.PI * 2);
        c.moveTo(2, 2);
        c.lineTo(8, 8);
        if (id === "tb-zoom") {
          c.moveTo(-5, -2);
          c.lineTo(1, -2);
          c.moveTo(-2, -5);
          c.lineTo(-2, 1);
        }
      } else if (id === "tb-marker") {
        c.moveTo(-7, -7);
        c.lineTo(7, -7);
        c.lineTo(0, 1);
        c.closePath();
        c.fillStyle = "#b1dfe2";
        c.fill();
        c.moveTo(0, 3);
        c.lineTo(0, 9);
      } else if (id === "tb-trace") {
        c.moveTo(-9, 5);
        c.lineTo(-4, -6);
        c.lineTo(2, -6);
        c.lineTo(7, 5);
        c.moveTo(5, 3);
        c.lineTo(5, 10);
        c.moveTo(2, 7);
        c.lineTo(9, 7);
      } else if (id === "tb-help") {
        c.arc(0, 0, 9, 0, Math.PI * 2);
        c.fillStyle = "#e2cd39";
        c.fill();
        text("?", 0, 4, 14, "#102729", "center");
      } else if (id === "tb-windows") {
        rect(-7, -7, 6, 6, "#d8e4dd");
        rect(1, -7, 6, 6, "#d8e4dd");
        rect(-7, 1, 6, 6, "#d8e4dd");
        rect(1, 1, 6, 6, "#d8e4dd");
      } else if (id === "tb-save") {
        c.rect(-7, -3, 14, 8);
        c.rect(-4, -9, 8, 6);
        c.rect(-4, 2, 8, 8);
      } else if (id === "tb-close") {
        c.moveTo(-6, -6);
        c.lineTo(6, 6);
        c.moveTo(6, -6);
        c.lineTo(-6, 6);
      } else if (id === "tb-delete") {
        c.rect(-4, -5, 8, 13);
        c.moveTo(-7, -7);
        c.lineTo(7, -7);
        c.moveTo(-2, -10);
        c.lineTo(2, -10);
      } else if (id === "tb-scpi") {
        text("SCPI", 0, 3, 7, "#d8e4dd", "center");
      } else if (id === "tb-tools") {
        c.moveTo(-7, -8);
        c.lineTo(7, 7);
        c.moveTo(-7, -8);
        c.lineTo(-7, -2);
        c.lineTo(-2, -7);
      } else {
        c.rect(-7, -7, 14, 14);
        c.moveTo(-4, 4);
        c.lineTo(4, -4);
      }
      c.stroke();
      c.restore();
    });
    drawTraceWorkspace(c, s, ui);
    znaKeys
      .filter((k) => k.id.startsWith("menu-"))
      .forEach((k) => text(k.label, k.x, k.y + 3, 9, "#c7d5d3", "center"));
    const menu = znaMenuItems(ui, s);
    rect(649, 58, 160, 500, "#12313b");
    if (ui.menu) {
      text(ui.menu, 658, 86, 14, "#bcf9ed");
      const layout = znaSofttool(ui, s);
      if (layout) {
        rect(649, 58, 160, 500, "#101719");
        text(layout.menu, 654, 84, 11, "#d8eaf0");
        const coordinates = softtoolKeys(layout);
        let y = 98;
        layout.rows.forEach((row, r) => {
          const h = row[0]?.heading ? 21 : 34;
          row.forEach((control, j) => {
            if (control.heading) {
              text(control.label, 703, y + 15, 8, "#c6e1ed", "center");
              return;
            }
            const k = coordinates.find((k) => k.slot === `${r}-${j}`)!;
            rect(
              k.x - k.w / 2,
              k.y - k.h / 2,
              k.w,
              k.h,
              control.disabled
                ? "#293438"
                : control.active
                  ? "#009de9"
                  : "#49626f",
            );
            const words = control.label.split(" ");
            const lines: string[] = [];
            let line = "";
            words.forEach((word) => {
              if ((line + " " + word).length > (row.length > 1 ? 9 : 18)) {
                if (line) lines.push(line);
                line = word;
              } else line = (line + " " + word).trim();
            });
            if (line) lines.push(line);
            lines
              .slice(0, 2)
              .forEach((l, i) =>
                text(
                  l,
                  k.x - k.w / 2 + 4,
                  k.y - k.h / 2 + 10 + i * 9,
                  7.5,
                  control.disabled ? "#94a5ad" : "#edf5fa",
                ),
              );
            if (control.value)
              text(
                control.value,
                k.x + k.w / 2 - 3,
                k.y + k.h / 2 - 4,
                8,
                control.disabled ? "#94a5ad" : "#edf5fa",
                "right",
              );
          });
          y += h;
        });
        coordinates
          .filter((k) => !k.slot)
          .forEach((k) => {
            const active = k.label === layout.tab;
            rect(
              k.x - k.w / 2,
              k.y - k.h / 2,
              k.w,
              k.h,
              k.disabled ? "#293438" : active ? "#009de9" : "#49626f",
            );
            const words = k.label.split(" ");
            words
              .slice(0, 3)
              .forEach((word, i) =>
                text(
                  word,
                  k.x - k.w / 2 + 3,
                  k.y - k.h / 2 + 11 + i * 9,
                  8,
                  k.disabled ? "#94a5ad" : "#edf5fa",
                ),
              );
          });
      } else {
        menu.forEach((item, i) => {
          rect(654, 100 + i * 35, 149, 31, "#25616e");
          const active =
            item.id === s.parameter ||
            traceFormats.find((f) => f.label === item.label)?.id === s.format;
          if (active) rect(654, 100 + i * 35, 3, 31, "#73e8c6");
          text(item.label, 662, 120 + i * 35, item.label.length > 21 ? 9 : 11);
        });
      }
    } else {
      for (const id of [
        "Go to Local",
        "remote-demo",
        "Clear Error",
        "User Menu",
        "Update Display",
        "On",
        "Once",
        "Off",
      ]) {
        const k = znaKeys.find((k) => k.id === id)!;
        rect(
          k.x - k.w / 2,
          k.y - k.h / 2,
          k.w,
          k.h,
          id === "remote-demo" ? "#1c5362" : "#235568",
        );
        k.label
          .split("\n")
          .forEach((line, i, a) =>
            text(
              line,
              k.x,
              k.y + (i - (a.length - 1) / 2) * 12 + 4,
              10,
              "#daf2ef",
              "center",
            ),
          );
      }
      text("SCPI Info", 698, 365, 11, "#e3efec", "center");
      text("Protocol", 666, 395, 10);
      text("DEMO · LOCAL", 666, 411, 10, "#90c5ca");
      text("No connection", 666, 449, 10, "#90c5ca");
    }
    text("Trace", 893, 62, 13, "#dfe9e9", "center");
    text("Stimulus", 1060, 62, 13, "#dfe9e9", "center");
    text("Channel", 893, 170, 13, "#dfe9e9", "center");
    text("System", 1059, 170, 13, "#dfe9e9", "center");
    znaKeys
      .filter((k) => k.x >= 823 && k.y < 555 && k.id !== "wheel")
      .forEach((k) => {
        const grad = c.createLinearGradient(0, k.y - k.h / 2, 0, k.y + k.h / 2);
        grad.addColorStop(
          0,
          ui.menu === k.id
            ? "#0f91b1"
            : k.id === "Preset"
              ? "#289777"
              : "#367c8c",
        );
        grad.addColorStop(1, k.id === "Preset" ? "#216d59" : "#1c5364");
        c.fillStyle = grad;
        c.fillRect(k.x - k.w / 2, k.y - k.h / 2, k.w, k.h);
        c.strokeStyle = "#0c3340";
        c.strokeRect(k.x - k.w / 2, k.y - k.h / 2, k.w, k.h);
        let lines = k.label.split(" ");
        if (k.label === "Pwr Bw Avg") lines = ["Pwr", "Bw Avg"];
        else if (k.label.includes("\n")) lines = k.label.split("\n");
        else if (lines.length === 1) lines = [k.label];
        if (lines.length > 2)
          lines = [lines.slice(0, -1).join(" "), lines.at(-1)!];
        lines.forEach((line, i, a) =>
          text(
            line,
            k.x,
            k.y + (i - (a.length - 1) / 2) * 12 + 4,
            k.id === "x1" || k.label.length > 8 ? 10 : 12,
            "#e1f5f2",
            "center",
          ),
        );
      });
    const wheel = c.createLinearGradient(1036, 0, 1106, 0);
    wheel.addColorStop(0, "#6d969e");
    wheel.addColorStop(0.8, "#17404c");
    wheel.addColorStop(1, "#447684");
    c.fillStyle = wheel;
    c.fillRect(1036, 344, 69, 189);
    for (let i = 0; i < 35; i++)
      rect(1041, 347 + i * 5, 28 - (i % 4) * 4, 1, "#9cc1c6");
    rect(826, 269, 298, 51, "#102e39");
    text(
      ui.field
        ? `${ui.field.toUpperCase()}   ${ui.entry ?? znaFieldValue(s, ui, ui.field)}`
        : "Select a setting",
      837,
      290,
      13,
      "#a5f1e4",
    );
    text(
      ui.field
        ? `${znaFieldUnit(ui.field)} · ENTER applies / ESC cancels`
        : "TOUCH CONTROL WINDOW",
      837,
      307,
      10,
      "#82a7b0",
    );
  } else text("STANDBY", 430, 309, 28, "#42585e", "center");
  const labels = ["Ext. Ref.", "Cal", "RF Interlock", "Remote", "User Defined"];
  labels.forEach((label, i) => {
    rect(
      838 + i * 62,
      581,
      5,
      4,
      (i === 1 && s.calibrated && s.calibration.correction && ui.power) ||
        (i === 3 && ui.remote && ui.power)
        ? "#a6e66b"
        : "#4c5656",
    );
    text(label, 847 + i * 62, 586, 7, "#c4d0ce");
  });
  [0, 1, 2].forEach((i) => {
    rect(25, 581 + i * 26, 37, 16, "#595f5e");
    rect(29, 585 + i * 26, 29, 7, "#0b1417");
    rect(31, 587 + i * 26, 23, 2, "#a9b8b1");
  });
  text("USB", 43, 568, 10, "#444e4d", "center");
  [1, 3, 2, 4].forEach((n, i) => {
    const x = 148 + i * 274;
    rect(x - 68, 611, 1, 122, "#939991");
    text(`Port ${n}`, x, 622, 16, "#263432", "center");
    text("Tx     Rx", x, 646, 9, "#4b5653", "center");
    rect(
      x - 15,
      650,
      10,
      4,
      s.rf &&
        ui.power &&
        n === (s.parameter === "S12" || s.parameter === "S22" ? 2 : 1)
        ? "#b5debb"
        : "#b5b9b1",
    );
    rect(x + 6, 650, 10, 4, s.rf && ui.power ? "#c7e3f0" : "#b5b9b1");
  });
  rect(27, 675, 31, 27, "#839893");
  text("⏻", 42, 695, 20, ui.power ? "#2ab89f" : "#4c615b", "center");
  text("All Ports +27 dBm RF / 30 V DC", 947, 733, 9, "#444a45");
  text("Avoid Static Discharge", 947, 748, 9, "#444a45");
  return canvas;
}
