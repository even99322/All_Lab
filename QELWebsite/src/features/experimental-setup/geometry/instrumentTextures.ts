import { CanvasTexture, SRGBColorSpace } from "three";

/** Locally drawn reference panel labels; no external photos or measured traces. */
export function instrumentTextures() {
  const textures: CanvasTexture[] = [];
  function panel(
    width: number,
    height: number,
    paint: (ctx: CanvasRenderingContext2D) => void,
  ) {
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    paint(canvas.getContext("2d")!);
    const texture = new CanvasTexture(canvas);
    texture.colorSpace = SRGBColorSpace;
    texture.anisotropy = 4;
    textures.push(texture);
    return texture;
  }
  const dc = [1, 2].map((number) =>
    panel(1024, 408, (ctx) => {
      ctx.fillStyle = "#d5d9d8";
      ctx.fillRect(0, 0, 1024, 408);
      ctx.fillStyle = "#63718a";
      ctx.font = "bold 30px Arial";
      ctx.fillText("YOKOGAWA", 30, 39);
      ctx.font = "19px Arial";
      ctx.fillText("GS200  DC VOLTAGE / CURRENT SOURCE", 264, 37);
      ctx.fillStyle = "#94a5bd";
      ctx.fillRect(29, 60, 727, 232);
      ctx.fillStyle = "#162c32";
      ctx.fillRect(41, 70, 702, 155);
      ctx.fillStyle = "#75eacb";
      ctx.font = "76px monospace";
      ctx.fillText("+000.000", 62, 178);
      ctx.font = "28px monospace";
      ctx.fillText("mA", 659, 173);
      ctx.font = "17px monospace";
      ctx.fillText("DC " + number + "  |  ILLUSTRATIVE", 53, 98);
      ctx.fillStyle = "#4c5c73";
      ctx.font = "15px Arial";
      for (let i = 0; i < 6; i++) {
        ctx.fillText("▲", 222 + i * 75, 256);
        ctx.fillText("▼", 222 + i * 75, 283);
      }
      const labels = ["FUNCTION", "RANGE", "LIMIT", "MODE", "STORE", "RECALL"];
      ctx.fillStyle = "#bfc8cb";
      labels.forEach((name, i) => {
        ctx.fillRect(184 + i * 93, 319, 81, 34);
        ctx.fillStyle = "#35454f";
        ctx.fillText(name, 187 + i * 93, 341);
        ctx.fillStyle = "#bfc8cb";
      });
      ctx.fillStyle = "#506174";
      ctx.fillText("POWER", 34, 334);
      ctx.fillText("OUTPUT", 845, 65);
      ctx.fillText("SENSE", 772, 98);
      ctx.fillText("A", 949, 126);
      ctx.fillText("B", 949, 229);
      ctx.fillText("GUARD", 827, 348);
      ctx.fillStyle = "#b1494d";
      ctx.fillRect(774, 32, 67, 35);
      ctx.fillStyle = "#fae8dd";
      ctx.fillText("OUT", 793, 57);
    }),
  );
  const vna = panel(1536, 983, (ctx) => {
    ctx.fillStyle = "#d8dbd7";
    ctx.fillRect(0, 0, 1536, 983);
    ctx.fillStyle = "#182128";
    ctx.fillRect(0, 0, 1536, 751);
    ctx.fillStyle = "#6e99b8";
    ctx.font = "bold 30px Arial";
    ctx.fillText("ROHDE & SCHWARZ", 42, 43);
    ctx.fillStyle = "#d0dbde";
    ctx.font = "22px Arial";
    ctx.fillText("ZNA  Vector Network Analyzer", 484, 42);
    ctx.fillStyle = "#0e2028";
    ctx.fillRect(39, 74, 986, 626);
    ctx.fillStyle = "#487077";
    ctx.fillRect(40, 75, 984, 39);
    ctx.fillStyle = "#d2e8e8";
    ctx.font = "20px monospace";
    ctx.fillText("S21  |  ILLUSTRATIVE TRACE", 63, 102);
    ctx.strokeStyle = "#4a666a";
    ctx.lineWidth = 2;
    for (let i = 0; i <= 10; i++) {
      const x = 66 + i * 82;
      ctx.beginPath();
      ctx.moveTo(x, 150);
      ctx.lineTo(x, 651);
      ctx.stroke();
    }
    for (let i = 0; i <= 8; i++) {
      const y = 150 + i * 62;
      ctx.beginPath();
      ctx.moveTo(66, y);
      ctx.lineTo(886, y);
      ctx.stroke();
    }
    ctx.strokeStyle = "#a0cf79";
    ctx.lineWidth = 4;
    ctx.beginPath();
    for (let i = 0; i < 240; i++) {
      const t = i / 239;
      const x = 66 + t * 820;
      const y = 275 + 132 * Math.exp(-(((t - 0.6) / 0.13) ** 2));
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
    ctx.fillStyle = "#9cb8bd";
    ctx.font = "16px Arial";
    ctx.fillText("Frequency", 375, 681);
    ctx.fillStyle = "#486970";
    ctx.fillRect(924, 144, 81, 507);
    ctx.fillStyle = "#294b55";
    ctx.fillRect(1050, 74, 445, 626);
    for (let row = 0; row < 8; row++)
      for (let col = 0; col < 3; col++) {
        ctx.fillStyle = row < 4 ? "#6a9397" : "#486c77";
        ctx.fillRect(1069 + col * 138, 105 + row * 70, 125, 56);
        ctx.fillStyle = "#e4efeb";
        ctx.font = "18px Arial";
        ctx.fillText(
          row < 4
            ? ["Trace", "Channel", "Sweep"][col]!
            : String((row - 4) * 3 + col),
          1082 + col * 138,
          140 + row * 70,
        );
      }
    ctx.fillStyle = "#516170";
    ctx.font = "22px Arial";
    ["Port 1", "Port 3", "Port 2", "Port 4"].forEach((label, i) =>
      ctx.fillText(label, 223 + i * 323, 790),
    );
    ctx.fillStyle = "#73ad8b";
    ctx.fillRect(49, 887, 24, 24);
    ctx.font = "15px Arial";
    ctx.fillStyle = "#5a6570";
    ctx.fillText("POWER", 35, 946);
    ctx.fillStyle = "#eef5e8";
    for (let i = 0; i < 4; i++) ctx.fillRect(292 + i * 323, 816, 21, 8);
  });
  return {
    dc,
    vna,
    dispose: () => textures.forEach((texture) => texture.dispose()),
  };
}
