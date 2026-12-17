import { useArtworkIds } from "./ids";
import { Artwork, Eyes, Glow, Marks, type ArtworkProps } from "./shared";

/** Spin twins: spin-up (ice blue) and spin-down (blush) glass spheres. */
export default function Spin({ layer }: ArtworkProps) {
  const id = useArtworkIds();
  const fill = (name: string) => `url(#${id(name)})`;
  const defs = (
    <defs>
      <radialGradient id={id("up")} cx=".32" cy=".24" r=".86">
        <stop stopColor="#f6f9ff" />
        <stop offset=".38" stopColor="#abc9eb" />
        <stop offset=".85" stopColor="#667fac" />
        <stop offset="1" stopColor="#b7ecff" />
      </radialGradient>
      <radialGradient id={id("down")} cx=".34" cy=".24" r=".86">
        <stop stopColor="#fffafd" />
        <stop offset=".5" stopColor="#debfd4" />
        <stop offset=".85" stopColor="#956f95" />
        <stop offset="1" stopColor="#ffd7ed" />
      </radialGradient>
      <radialGradient id={id("visor")} cx=".42" cy=".32" r=".8">
        <stop stopColor="#25304d" />
        <stop offset=".7" stopColor="#0d1428" />
        <stop offset="1" stopColor="#060a16" />
      </radialGradient>
      <linearGradient id={id("ring")}>
        <stop stopColor="#8fdcff" stopOpacity=".7" />
        <stop offset=".5" stopColor="#e9f4ff" stopOpacity=".55" />
        <stop offset="1" stopColor="#ffb3da" stopOpacity=".75" />
      </linearGradient>
      <Glow id={id("glow")} blur={2} />
    </defs>
  );
  if (layer === "front")
    return (
      <Artwork>
        {defs}
        <g className="companion-shield spin-up-guard">
          <ellipse
            cx="66"
            cy="120"
            rx="27"
            ry="13"
            transform="rotate(-4 66 120)"
            fill={fill("down")}
            stroke="#e2f7ff"
            strokeWidth="1.1"
          />
        </g>
        <g className="companion-shield spin-down-guard">
          <ellipse
            cx="130"
            cy="98"
            rx="27"
            ry="13"
            transform="rotate(20 130 98)"
            fill={fill("up")}
            stroke="#ffe6f3"
            strokeWidth="1.1"
          />
        </g>
      </Artwork>
    );
  const twin = (
    kind: "up" | "down",
    x: number,
    y: number,
    turn: number,
    eye: string,
    halo: string,
  ) => (
    <g transform={`translate(${x} ${y}) rotate(${turn})`}>
      <g className={`spin-lean spin-lean--${kind}`}>
        <g className={`companion-twin companion-twin--${kind}`}>
          <g filter={`url(#${id("glow")})`}>
            <ellipse
              cy="-56"
              rx="26"
              ry="8"
              fill="none"
              stroke={halo}
              strokeWidth="2.8"
              className="companion-orbit"
            />
            <path
              d={
                kind === "up"
                  ? "M0-40v-34m-8 10 8-10 8 10"
                  : "M0-78v32m-8-10 8 10 8-10"
              }
              stroke={halo}
              strokeWidth="4"
              strokeLinecap="round"
              strokeLinejoin="round"
              fill="none"
            />
          </g>
          <circle
            r="42"
            fillOpacity=".93"
            fill={fill(kind)}
            stroke="#f6f9ff"
            strokeOpacity=".75"
            strokeWidth="1.3"
          />
          <path
            d="M-31-22q10-16 30-17"
            stroke="#fff"
            strokeWidth="1.4"
            fill="none"
            opacity=".85"
            strokeLinecap="round"
          />
          <rect
            x="-29"
            y="-14"
            width="58"
            height="38"
            rx="18"
            fill={fill("visor")}
          />
          <rect
            x="-29"
            y="-14"
            width="58"
            height="38"
            rx="18"
            fill="none"
            stroke={halo}
            strokeOpacity=".55"
            strokeWidth="1.1"
          />
          <ellipse
            cx="-14"
            cy="-26"
            rx="10"
            ry="5"
            transform="rotate(-32 -14 -26)"
            fill="white"
            opacity=".32"
            filter={fill("glow")}
          />
          <Eyes
            x={0}
            y={4}
            span={26}
            size={1.02}
            color={eye}
            glow={id("glow")}
            expression={kind === "up" ? "calm" : "smiling"}
          />
        </g>
      </g>
    </g>
  );
  return (
    <Artwork>
      {defs}
      {/* shared orbit: far half behind the twins */}
      <path
        d="M6 103C9 72 178 89 194 137"
        fill="none"
        stroke={fill("ring")}
        strokeWidth="4"
        opacity=".5"
      />
      {twin("down", 131, 94, 20, "#ffc2e3", "#ffb8dc")}
      {twin("up", 66, 116, -4, "#9eeaff", "#9fe6ff")}
      {/* near half of the orbit in front of both bodies */}
      <path
        d="M6 103C-2 145 193 188 194 137"
        fill="none"
        stroke={fill("ring")}
        strokeWidth="5.5"
        opacity=".85"
        filter={`url(#${id("glow")})`}
      />
      <Marks x={164} y={40} color="#ffd1ea" accent="#9feaff" />
    </Artwork>
  );
}
