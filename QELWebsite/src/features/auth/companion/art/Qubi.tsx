import { useArtworkIds } from "./ids";
import { Artwork, Eyes, Glow, Marks, type ArtworkProps } from "./shared";

/** Paddle hand: a rounded cone with a cyan inner disc (turnaround sheet). */
function Paddle({
  className,
  cx,
  cy,
  turn,
  shell,
}: {
  className: string;
  cx: number;
  cy: number;
  turn: number;
  shell: string;
}) {
  return (
    <g className={`companion-hand ${className}`}>
      <g transform={`rotate(${turn} ${cx} ${cy})`}>
        <path
          d={`M${cx - 20} ${cy + 2}c0-12 9-18 20-18s20 6 20 18c0 7-9 10-20 10s-20-3-20-10Z`}
          fill={shell}
          stroke="#c6d5ea"
          strokeWidth="1.1"
        />
        <ellipse
          cx={cx}
          cy={cy + 2}
          rx="12"
          ry="6"
          fill="#6c8fba"
          opacity=".48"
          stroke="#6fd3ff"
          strokeWidth="1.3"
        />
      </g>
    </g>
  );
}

/** Qubi, quantum navigator: chubby white helmet, dark visor, cyan eyes, orbit with beads. */
export default function Qubi({ layer }: ArtworkProps) {
  const id = useArtworkIds();
  const fill = (name: string) => `url(#${id(name)})`;
  const defs = (
    <defs>
      <radialGradient id={id("shell")} cx=".32" cy=".12" r=".91">
        <stop stopColor="#fff" />
        <stop offset=".28" stopColor="#f3f2ff" />
        <stop offset=".55" stopColor="#bebfdf" />
        <stop offset=".79" stopColor="#737fa6" />
        <stop offset=".93" stopColor="#a4badc" />
        <stop offset="1" stopColor="#b8eaff" />
      </radialGradient>
      <radialGradient id={id("visor")} cx=".52" cy=".61" r=".65">
        <stop stopColor="#070e21" />
        <stop offset=".62" stopColor="#101b38" />
        <stop offset=".85" stopColor="#344367" />
        <stop offset="1" stopColor="#090c23" />
      </radialGradient>
      <radialGradient id={id("glint")}>
        <stop stopColor="white" stopOpacity=".85" />
        <stop offset="1" stopColor="white" stopOpacity="0" />
      </radialGradient>
      <linearGradient id={id("ring")}>
        <stop stopColor="#8fdcff" stopOpacity=".5" />
        <stop offset=".5" stopColor="#c8f3ff" />
        <stop offset="1" stopColor="#5f9cf0" stopOpacity=".7" />
      </linearGradient>
      <radialGradient id={id("orb")} cx=".35" cy=".3" r=".75">
        <stop stopColor="#ffffff" />
        <stop offset=".5" stopColor="#bdefff" />
        <stop offset="1" stopColor="#5fc4f2" />
      </radialGradient>
      <Glow id={id("glow")} blur={2.2} />
    </defs>
  );
  if (layer === "front")
    return (
      <Artwork>
        {defs}
        <Paddle
          className="qubi-left"
          cx={36}
          cy={153}
          turn={12}
          shell={fill("shell")}
        />
        <Paddle
          className="qubi-right"
          cx={158}
          cy={153}
          turn={-38}
          shell={fill("shell")}
        />
      </Artwork>
    );
  return (
    <Artwork>
      {defs}
      <g className="companion-float">
        {/* Orbit behind the helmet */}
        <g className="companion-orbit" filter={`url(#${id("glow")})`}>
          <path
            d="M15 144C-1 88 70 17 136 33C188 45 195 92 178 124"
            fill="none"
            stroke={fill("ring")}
            strokeWidth="2.3"
          />
          <circle
            className="qubi-bead"
            cx="134"
            cy="33"
            r="11"
            fill={fill("orb")}
          />
        </g>
        <g className="companion-head">
          <g transform="rotate(-14 100 102)">
            <ellipse
              cx="100"
              cy="103"
              rx="66"
              ry="54"
              fill={fill("shell")}
              stroke="#e7eaff"
              strokeWidth=".85"
            />
            <path
              d="M45 100q-3-35 52-46"
              stroke="white"
              strokeWidth="1.2"
              opacity=".6"
              fill="none"
            />
            <path
              d="M64 107C64 82 85 61 115 61S160 80 160 102C160 123 138 120 111 123S64 134 64 107Z"
              fill={fill("visor")}
              stroke="#cacbea"
              strokeWidth="1.45"
            />
            <ellipse
              cx="90"
              cy="73"
              rx="14"
              ry="4"
              transform="rotate(-19 90 73)"
              fill={fill("glint")}
            />
            <Eyes
              x={113}
              y={96}
              span={43}
              size={1.46}
              expression="smiling"
              color="#93ecff"
              glow={id("glow")}
            />
          </g>
        </g>
        <path
          className="companion-orbit"
          d="M14 121C-8 192 152 128 183 87"
          stroke={fill("ring")}
          strokeWidth="2.4"
          opacity=".78"
          fill="none"
        />
        <Marks x={160} y={46} color="#8fe9ff" accent="#ffe39a" />
      </g>
    </Artwork>
  );
}
