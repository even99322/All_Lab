import { useId } from "react";
import "./photon-magnon.css";
/** Harder et al., Level attraction due to dissipative magnon-photon coupling, PRL 121, 137203 (2018). */
export const magnonicsReference =
  "https://doi.org/10.1103/PhysRevLett.121.137203";

/** Wavy path from (x1,y1) to (x2,y2), tapered at both ends. */
function wavy(x1: number, y1: number, x2: number, y2: number, waves = 3) {
  const dx = x2 - x1,
    dy = y2 - y1,
    len = Math.hypot(dx, dy);
  const nx = -dy / len,
    ny = dx / len;
  const n = waves * 8;
  let d = `M${x1} ${y1}`;
  for (let i = 1; i <= n; i++) {
    const s = i / n;
    const w = Math.sin(2 * Math.PI * waves * s) * 6 * Math.sin(Math.PI * s);
    d += `L${(x1 + dx * s + nx * w).toFixed(1)} ${(y1 + dy * s + ny * w).toFixed(1)}`;
  }
  return d;
}

/** Reference sketch of the photon–magnon coupled-mode model, NOT the apparatus above.
 * Photon mode a and magnon mode m: coherent coupling J, dissipative coupling Γ = √(κγ)
 * via a shared traveling wave; β/α intrinsic loss, κ/γ external loss into the wave.
 */
export function PhotonMagnonDiagram({
  locale,
  label,
}: {
  locale: "en" | "zh-TW";
  label?: string;
}) {
  const id = useId(),
    zh = locale === "zh-TW";
  const c = zh
    ? {
        title: "光子–磁振子耦合：概念示意",
        description:
          "光子模態 a 與磁振子模態 m 之間有相干耦合 J（上方藍色雙向箭頭）。兩者都漏到同一條行波：κ、γ 為外部損耗；共用行波產生耗散耦合 Γ = √κγ（下方綠色虛線）。β、α 為各自的內部損耗。概念示意，非實際架設。",
        reference: "概念示意 · 耦合模型",
        wave: "行波",
        photon: "光子模態",
        magnon: "磁振子模態",
      }
    : {
        title: "Photon–magnon coupling: conceptual sketch",
        description:
          "Photon mode a and magnon mode m share a coherent coupling J (blue two-way arrow above). Both leak into the same traveling wave: κ and γ are external losses, and the shared wave produces a dissipative coupling Γ = √κγ (green dashed arrow below). β and α are intrinsic losses. Conceptual sketch; not the real apparatus.",
        reference: "Conceptual sketch · coupled-mode model",
        wave: "Traveling wave",
        photon: "Photon mode",
        magnon: "Magnon mode",
      };
  const arrow = `url(#${id}-arrow)`;
  return (
    <svg
      className="photon-magnon-diagram"
      viewBox="0 0 660 390"
      role="img"
      aria-label={label ?? c.title}
      aria-describedby={`${id}-desc`}
    >
      <title>{c.title}</title>
      <desc id={`${id}-desc`}>{c.description}</desc>
      <defs>
        <marker
          id={`${id}-arrow`}
          viewBox="0 0 10 10"
          refX="8"
          refY="5"
          markerWidth="5"
          markerHeight="5"
          orient="auto-start-reverse"
        >
          <path d="M0 0 10 5 0 10Z" fill="context-stroke" />
        </marker>
      </defs>
      <text className="pm-small" x="330" y="30" textAnchor="middle">
        {c.reference}
      </text>
      <path
        data-coupling="coherent"
        className="pm-coherent"
        d="M250 150Q330 70 410 150"
        markerStart={arrow}
        markerEnd={arrow}
      />
      <text
        className="pm-label pm-coherent-text"
        x="330"
        y="92"
        textAnchor="middle"
      >
        J
      </text>
      <path
        data-coupling="dissipative"
        className="pm-dissipative"
        d="M252 214Q330 268 408 214"
        markerStart={arrow}
        markerEnd={arrow}
      />
      <text
        className="pm-label pm-dissipative-text"
        x="330"
        y="230"
        textAnchor="middle"
      >
        Γ = √κγ
      </text>
      <g data-mode="photon">
        <circle className="pm-photon-surface" cx="210" cy="182" r="40" />
        <text className="pm-mode-letter" x="210" y="192" textAnchor="middle">
          a
        </text>
      </g>
      <g data-mode="magnon">
        <circle className="pm-magnon-surface" cx="450" cy="182" r="40" />
        <text className="pm-mode-letter" x="450" y="192" textAnchor="middle">
          m
        </text>
      </g>
      <path
        data-channel="photon-intrinsic"
        className="pm-loss"
        d={wavy(176, 160, 120, 112)}
        markerEnd={arrow}
      />
      <text className="pm-label" x="104" y="104">
        β
      </text>
      <path
        data-channel="magnon-intrinsic"
        className="pm-loss"
        d={wavy(484, 160, 540, 112)}
        markerEnd={arrow}
      />
      <text className="pm-label" x="546" y="104">
        α
      </text>
      <path
        data-channel="photon-external"
        className="pm-loss"
        d={wavy(196, 220, 180, 292)}
        markerEnd={arrow}
      />
      <text className="pm-label" x="150" y="268">
        κ
      </text>
      <path
        data-channel="magnon-external"
        className="pm-loss"
        d={wavy(464, 220, 480, 292)}
        markerEnd={arrow}
      />
      <text className="pm-label" x="498" y="268">
        γ
      </text>
      <g data-reservoir="waveguide">
        <rect
          className="pm-reservoir-surface"
          x="70"
          y="298"
          width="520"
          height="40"
          rx="6"
        />
        <path
          className="pm-wave"
          d={wavy(110, 318, 200, 318, 3)}
          markerEnd={arrow}
        />
        <text className="pm-label" x="370" y="326" textAnchor="middle">
          {c.wave}
        </text>
      </g>
      <text className="pm-small" x="330" y="374" textAnchor="middle">
        a · {c.photon} · m · {c.magnon}
      </text>
    </svg>
  );
}
