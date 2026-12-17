import { CanvasTexture, SRGBColorSpace } from "three";
import type { EquipmentKind } from "../config/equipment";
import { instrumentTextures } from "./instrumentTextures";

/** Procedural panel artwork informed by supplied photos; traces are illustrative. */
export function equipmentPanel(
  kind: Exclude<EquipmentKind, "electromagnet" | "computer">,
  lowerDC = false,
) {
  if (kind === "vna" || kind === "dc") {
    const legacy = instrumentTextures();
    return {
      texture: kind === "vna" ? legacy.vna : legacy.dc[lowerDC ? 1 : 0]!,
      dispose: legacy.dispose,
    };
  }
  const canvas = document.createElement("canvas");
  canvas.width = 1536;
  canvas.height = 640;
  const c = canvas.getContext("2d")!;
  const quantum = kind === "quantum-controller",
    source = kind === "rf-source";
  c.fillStyle = quantum || source ? "#dbdfde" : "#2b3036";
  c.fillRect(0, 0, 1536, 640);
  c.fillStyle = quantum ? "#4d80b8" : source ? "#1e6499" : "#d4dce1";
  c.font = "bold 35px Arial";
  c.fillText(
    quantum ? "Zurich Instruments" : source ? "ROHDE & SCHWARZ" : "KEYSIGHT",
    100,
    52,
  );
  c.font = "26px Arial";
  c.fillText(
    quantum
      ? "SHFQC · Qubit Controller"
      : source
        ? "SGMA · SGS100A RF SOURCE"
        : kind === "spectrum-analyzer"
          ? "EXA · Signal Analyzer"
          : "EXG · Analog Signal Generator",
    quantum ? 838 : source ? 640 : 760,
    52,
  );
  if (quantum) {
    c.strokeStyle = "#8ca5b6";
    c.lineWidth = 2;
    c.beginPath();
    c.moveTo(46, 95);
    c.lineTo(1485, 95);
    c.stroke();
    c.fillStyle = "#678d9d";
    c.font = "20px Arial";
    c.fillText("Quantum Analyzer", 46, 132);
    c.fillText("Signal Generator", 476, 132);
    for (let col = 0; col < 8; col++)
      for (let row = 0; row < 4; row++) {
        const x = 96 + col * 157,
          y = 182 + row * 105;
        c.fillStyle = "#607c8d";
        c.font = "17px Arial";
        c.fillText(["Trig", "Mark", "Aux In", "Out"][row]!, x + 19, y - 10);
        for (let i = 0; i < 5; i++) {
          c.fillStyle = "#343d43";
          c.fillRect(x - 36 + i * 7, y - 9, 3, 71);
        }
      }
    c.fillStyle = "#4d80b8";
    c.font = "24px Arial";
    for (let i = 0; i < 6; i++) c.fillText(String(i + 1), 488 + i * 157, 605);
  } else if (source) {
    c.fillStyle = "#1b2c32";
    c.fillRect(43, 170, 865, 320);
    c.fillStyle = "#bfcfd3";
    c.font = "25px Arial";
    ["POWER", "RF ON", "REF EXT", "ERROR", "LAN"].forEach((name, i) =>
      c.fillText(name, 72 + i * 158, 238),
    );
    for (let r = 0; r < 7; r++)
      for (let col = 0; col < 5; col++) {
        c.fillStyle = "#2e3b40";
        c.fillRect(998 + col * 96, 171 + r * 45, 69, 17);
      }
  } else {
    c.fillStyle = "#111a22";
    c.fillRect(82, 120, 871, 416);
    c.fillStyle = "#3e6b83";
    c.fillRect(99, 137, 838, 35);
    c.fillStyle = "#c2dae7";
    c.font = "19px Arial";
    c.fillText("ILLUSTRATIVE DISPLAY", 117, 162);
    if (kind === "spectrum-analyzer") {
      c.strokeStyle = "#3b5d6a";
      c.lineWidth = 2;
      for (let i = 0; i < 11; i++) {
        c.beginPath();
        c.moveTo(127 + i * 74, 204);
        c.lineTo(127 + i * 74, 492);
        c.stroke();
      }
      for (let i = 0; i < 6; i++) {
        c.beginPath();
        c.moveTo(127, 204 + i * 57);
        c.lineTo(867, 204 + i * 57);
        c.stroke();
      }
      c.strokeStyle = "#cedc6b";
      c.lineWidth = 3;
      c.beginPath();
      for (let i = 0; i < 300; i++) {
        const x = 127 + i * 2.46,
          y =
            412 -
            120 * Math.exp(-(((i - 160) / 10) ** 2)) +
            Math.sin(i * 11) * 15 +
            Math.sin(i * 3.7) * 9;
        if (i) c.lineTo(x, y);
        else c.moveTo(x, y);
      }
      c.stroke();
      c.fillStyle = "#5185a3";
      c.fillRect(867, 186, 57, 313);
    } else {
      c.fillStyle = "#c1d9c5";
      c.fillRect(111, 190, 813, 300);
      c.fillStyle = "#2a4d4a";
      c.font = "27px monospace";
      c.fillText("FREQUENCY", 137, 244);
      c.fillText("OUTPUT LEVEL", 620, 244);
      c.font = "55px monospace";
      c.fillText("— — — GHz", 140, 335);
      c.fillText("— dBm", 628, 335);
    }
    c.fillStyle = "#182027";
    for (let col = 0; col < 5; col++)
      for (let row = 0; row < 7; row++) {
        c.fillRect(1001 + col * 92, 137 + row * 48, 69, 31);
        c.fillStyle = "#bac6cd";
        c.font = "13px Arial";
        c.fillText(String((col + row) % 10), 1024 + col * 92, 159 + row * 48);
        c.fillStyle = "#182027";
      }
  }
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.anisotropy = 4;
  return { texture, dispose: () => texture.dispose() };
}
