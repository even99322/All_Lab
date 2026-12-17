import { useArtworkIds } from "./ids";
import { Artwork, Eyes, Glow, Marks, Star, type ArtworkProps } from "./shared";

/** dome body with soft jelly feet along the bottom */
const BODY =
  "M34 128C28 90 59 58 96 58C143 58 170 88 164 128C163 142 183 153 164 157C152 160 148 145 137 149C132 169 110 162 101 148C87 140 71 169 55 157C41 149 37 147 34 128Z";
const EARS =
  "M43 101C39 76 40 25 55 32Q72 37 96 68ZM112 68C183 5 167 70 156 105Z";
/** Pola, wave sprite: translucent lavender jelly cat with a beaded ring and a pink wave. */
export default function Pola({ layer }: ArtworkProps) {
  const id = useArtworkIds();
  const fill = (name: string) => `url(#${id(name)})`;
  const defs = (
    <defs>
      <radialGradient id={id("body")} cx=".48" cy=".48" r=".54">
        <stop stopColor="#6156b8" />
        <stop offset=".63" stopColor="#8170db" stopOpacity="1" />
        <stop offset=".85" stopColor="#afa7ff" stopOpacity=".99" />
        <stop offset="1" stopColor="#dfc6ff" />
      </radialGradient>
      <radialGradient id={id("gleam")}>
        <stop stopColor="white" stopOpacity=".93" />
        <stop offset="1" stopColor="#f5f0ff" stopOpacity="0" />
      </radialGradient>
      <radialGradient id={id("ear")} cx=".5" cy=".6" r=".6">
        <stop stopColor="#8fd0ff" stopOpacity=".95" />
        <stop offset=".6" stopColor="#9a86ff" stopOpacity=".55" />
        <stop offset="1" stopColor="#d6a8ff" stopOpacity=".2" />
      </radialGradient>
      <radialGradient id={id("inner")} cx=".5" cy=".55" r=".5">
        <stop stopColor="#9fd8ff" stopOpacity=".55" />
        <stop offset=".6" stopColor="#b99cff" stopOpacity=".18" />
        <stop offset="1" stopColor="#b99cff" stopOpacity="0" />
      </radialGradient>
      <linearGradient id={id("wave")}>
        <stop stopColor="#ffb3e3" />
        <stop offset=".5" stopColor="#ffd2f0" />
        <stop offset="1" stopColor="#f2a6e8" />
      </linearGradient>
      <linearGradient id={id("tail")} x2=".9" y2=".4">
        <stop stopColor="#b9afff" />
        <stop offset=".37" stopColor="#9b82ee" />
        <stop offset=".8" stopColor="#be9afb" />
        <stop offset="1" stopColor="#ffe3ff" />
      </linearGradient>
      <Glow id={id("glow")} blur={2.2} />
      <Glow id={id("soft")} blur={1.4} />
    </defs>
  );
  // Keep the wave in front of the glass, in sync with the body behind it.
  if (layer === "front")
    return (
      <Artwork>
        {defs}
        <g className="companion-float">
          {" "}
          <g className="pola-sweep">
            <g className="pola-tail">
              <path
                d="M161 129C150 159 126 138 102 140S72 153 56 140Q47 128 39 134C62 133 66 115 88 119S123 124 142 118Q158 114 161 129Z"
                fill={fill("tail")}
                stroke="#fce3ff"
                strokeWidth="1.2"
              />
              <path
                d="M55 134Q78 114 101 124T154 129"
                stroke="#ffddfa"
                strokeWidth="2"
                fill="none"
                opacity=".75"
              />
            </g>
            <path
              d="M14 139C36 135 32 118 49 143S72 154 83 134S104 126 113 137S127 149 140 123S159 131 170 119L187 103"
              fill="none"
              stroke={fill("wave")}
              strokeWidth="3.2"
              strokeLinecap="round"
              filter={`url(#${id("glow")})`}
              className="companion-orbit pola-wave"
            />
          </g>{" "}
        </g>
      </Artwork>
    );
  return (
    <Artwork>
      {defs}
      <g className="companion-float">
        {/* beaded ring, far half behind the body */}
        <path
          d="M7 130C8 95 194 54 193 91"
          fill="none"
          stroke="#c9d8ff"
          strokeWidth="1.8"
          opacity=".6"
          className="companion-orbit"
        />
        <g className="companion-head">
          <path
            d={EARS}
            fill={fill("body")}
            stroke="#f1e6ff"
            strokeWidth="1.4"
          />
          <path
            d="M56 58c-3 11-1 22 4 30l16-11c-5-8-12-15-20-19Zm88 0c3 11 1 22-4 30l-16-11c5-8 12-15 20-19Z"
            fill={fill("ear")}
          />
          <path d={BODY} fill="#7565bf" />
          <path
            d={BODY}
            fill={fill("body")}
            stroke="#f1e6ff"
            strokeWidth="1.4"
          />
          <ellipse
            cx="77"
            cy="75"
            rx="27"
            ry="10"
            transform="rotate(-24 77 75)"
            fill={fill("gleam")}
          />
          <ellipse
            cx="146"
            cy="90"
            rx="6"
            ry="18"
            transform="rotate(-30 146 90)"
            opacity=".5"
            fill={fill("gleam")}
          />
          <ellipse cx="100" cy="141" rx="56" ry="13" fill={fill("inner")} />
          <g filter={`url(#${id("soft")})`}>
            <Star x={140} y={96} r={3.4} color="#fff6ff" />
            <Star x={62} y={140} r={2.6} color="#ffe0f6" />
            <circle cx="124" cy="82" r="1.3" fill="#fff" />
          </g>
          {[68, 132].map((cx) => (
            <ellipse
              key={cx}
              cx={cx}
              cy="122"
              rx="8"
              ry="4.5"
              fill="#ff9fd8"
              opacity=".09"
            />
          ))}
          <Eyes
            x={100}
            y={98}
            span={44}
            size={1.6}
            color="#fff8ff"
            core="#ffffff"
            mouth="cat"
            glow={id("glow")}
          />
        </g>
        {/* near half of the beaded ring and the pink wave in front */}
        <g className="companion-orbit">
          <path
            d="M7 130C7 165 193 129 193 91"
            fill="none"
            stroke="#b3dfff"
            strokeWidth="2.7"
            opacity=".6"
          />
          {[22, 48, 152, 178].map((x, i) => (
            <circle
              key={x}
              cx={x}
              cy={[143, 145, 122, 109][i]}
              r="2"
              fill="#e6eeff"
              opacity=".75"
            />
          ))}
        </g>
        <Marks x={156} y={44} color="#e7d4ff" accent="#ffd0ef" />
      </g>
    </Artwork>
  );
}
