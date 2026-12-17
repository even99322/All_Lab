import { sampleCurve, strip, type Pt, type Segment } from "../ribbon";
import { useArtworkIds } from "./ids";
import { Artwork, Eyes, Glow, Marks, Star, type ArtworkProps } from "./shared";

// Enti's broad cheeks and tapered ears share a tilted local coordinate system.
const HEAD =
  "M44 82C44 55 69 34 100 34S156 54 156 82C156 109 130 121 100 121S44 109 44 82Z";
const EARS =
  "M56 87C36 66 32 22 43 18C50 12 76 30 89 46ZM144 87C164 66 168 22 157 18C150 12 124 30 111 46Z";
const EAR_INNER =
  "M55 72Q38 16 54 29Q68 38 75 55ZM145 72Q162 16 146 29Q132 38 125 55Z";

/** star specks inside the head: [x, y, r, opacity] */
const STARS: [number, number, number, number][] = [
  [64, 66, 1.1, 0.9],
  [74, 52, 0.7, 0.7],
  [88, 104, 0.8, 0.6],
  [118, 106, 1, 0.8],
  [136, 62, 1.3, 0.9],
  [128, 50, 0.7, 0.6],
  [58, 92, 0.9, 0.7],
  [146, 92, 0.8, 0.7],
  [80, 118, 0.6, 0.5],
  [124, 120, 0.7, 0.6],
  [70, 80, 0.5, 0.5],
  [132, 82, 0.6, 0.6],
  [106, 46, 0.6, 0.6],
  [94, 58, 0.5, 0.5],
];

/** Glass ribbons as flowing Bézier chains (left side; the right is mirrored). */
const ribbon = (pts: Pt[], wide: number) =>
  strip(
    sampleCurve(pts),
    (t) => 2.4 + (wide - 2.4) * Math.sin(Math.PI * t) ** 0.8,
  );
const mirror = (pts: Pt[]): Pt[] => pts.map(([x, y]) => [200 - x, y]);
// wide upper loop: out from behind the body and back (far half / near half)
// A single moving orbit. Its far arc stays behind the head even at eye level.
const far = ribbon(
  [
    [42, 117],
    [42, 91],
    [158, 91],
    [158, 117],
  ],
  10,
);
const near = strip(
  sampleCurve(
    [
      [42, 117],
      [42, 138],
      [158, 138],
      [158, 117],
    ],
    42,
  ),
  (t) => 3 + 17 * Math.sin(Math.PI * t) ** 0.65,
);
const outer: Pt[] = [
  [101, 118],
  [64, 69],
  [5, 52],
  [9, 91],
  [14, 123],
  [76, 135],
  [100, 116],
];
const loops = [ribbon(outer, 11), ribbon(mirror(outer), 13)];
const inner = ribbon(
  [
    [68, 127],
    [78, 101],
    [173, 132],
    [147, 149],
    [124, 164],
    [61, 148],
    [68, 127],
  ],
  10,
);

/** Translucent glass band: tinted fill, pale rim, a bright streak and sparks. */
function Band({
  seg,
  fill,
  glow,
}: {
  seg: Segment;
  fill: string;
  glow: string;
}) {
  return (
    <g filter={`url(#${glow})`}>
      <path
        d={seg.shape}
        fill={fill}
        stroke="#d6e2ff"
        strokeOpacity=".64"
        strokeWidth=".9"
        strokeLinejoin="round"
      />
      <path
        d={seg.spine}
        fill="none"
        stroke="#ffffff"
        strokeOpacity=".22"
        strokeWidth=".8"
        strokeLinecap="round"
      />
      {seg.sparks.map(([x, y]) => (
        <circle key={`${x}-${y}`} cx={x} cy={y} r=".9" fill="#ffffff" />
      ))}
    </g>
  );
}

export default function Enti({ layer }: ArtworkProps) {
  const id = useArtworkIds();
  const fill = (name: string) => `url(#${id(name)})`;
  const defs = (
    <defs>
      <radialGradient id={id("space")} cx=".48" cy=".62" r=".65">
        <stop stopColor="#0e0c25" />
        <stop offset=".55" stopColor="#191644" />
        <stop offset="1" stopColor="#8d94f1" />
      </radialGradient>
      <radialGradient id={id("neb-a")}>
        <stop stopColor="#878fff" stopOpacity=".44" />
        <stop offset="1" stopColor="#8f6bff" stopOpacity="0" />
      </radialGradient>
      <radialGradient id={id("neb-b")}>
        <stop stopColor="#7245e9" stopOpacity=".56" />
        <stop offset="1" stopColor="#4f86ff" stopOpacity="0" />
      </radialGradient>
      <radialGradient id={id("neb-c")}>
        <stop stopColor="#ffd5ff" stopOpacity=".38" />
        <stop offset="1" stopColor="#ff8fd0" stopOpacity="0" />
      </radialGradient>
      <radialGradient id={id("rim")} cx=".5" cy=".5" r=".5">
        <stop offset=".78" stopColor="#b9a8ff" stopOpacity="0" />
        <stop offset=".95" stopColor="#c9bbff" stopOpacity=".55" />
        <stop offset="1" stopColor="#e6dcff" stopOpacity=".85" />
      </radialGradient>
      <linearGradient id={id("ear")} x1=".45" y1="0" x2=".52" y2="1">
        <stop stopColor="#f4faff" />
        <stop offset=".13" stopColor="#a7beff" />
        <stop offset=".33" stopColor="#af90ed" />
        <stop offset=".68" stopColor="#403ea3" />
        <stop offset="1" stopColor="#161338" />
      </linearGradient>
      <radialGradient id={id("earLight")}>
        <stop stopColor="#4191ff" />
        <stop offset=".55" stopColor="#4539ba" />
        <stop offset=".87" stopColor="#b184e9" />
        <stop offset="1" stopColor="#ffddf6" />
      </radialGradient>
      <radialGradient id={id("glint")}>
        <stop stopColor="#ffffff" />
        <stop offset="1" stopColor="#d7e5ff" stopOpacity="0" />
      </radialGradient>
      <linearGradient id={id("glass")} x2="1" y2=".4">
        <stop stopColor="#e9edff" stopOpacity=".85" />
        <stop offset=".2" stopColor="#85bcff" stopOpacity=".48" />
        <stop offset=".54" stopColor="#9482ff" stopOpacity=".35" />
        <stop offset=".85" stopColor="#9578f7" stopOpacity=".6" />
        <stop offset="1" stopColor="#ffdefd" stopOpacity=".75" />
      </linearGradient>
      <linearGradient id={id("silk")} x2=".94" y2=".35">
        <stop stopColor="#d7faff" />
        <stop offset=".18" stopColor="#909dff" stopOpacity=".86" />
        <stop offset=".53" stopColor="#8364e6" stopOpacity=".86" />
        <stop offset=".85" stopColor="#b7aaff" stopOpacity=".92" />
        <stop offset="1" stopColor="#fbf6ff" />
      </linearGradient>
      <clipPath id={id("head-clip")}>
        <path d={HEAD} />
      </clipPath>
      <filter id={id("blur")} x="-50%" y="-50%" width="200%" height="200%">
        <feGaussianBlur stdDeviation="5" />
      </filter>
      <Glow id={id("glow")} blur={1.6} />
      <Glow id={id("soft")} blur={2.6} />
    </defs>
  );
  const glass = fill("glass");

  // Keep the wave in front of the glass, in sync with the body behind it.
  if (layer === "front")
    return (
      <Artwork>
        {defs}
        <g className="companion-float">
          {" "}
          <g className="enti-lift">
            <g className="enti-cross">
              <Band seg={near} fill={fill("silk")} glow={id("glow")} />
              <path
                d="M48 122 Q93 134 151 122"
                fill="none"
                stroke="#eee6ff"
                strokeWidth=".8"
                opacity=".58"
              />
              <Star x={76} y={135} r={2} color="white" />
              <Star x={130} y={127} r={1.5} color="white" />
            </g>
          </g>
        </g>
      </Artwork>
    );
  return (
    <Artwork>
      {defs}
      <g className="companion-float">
        <g className="companion-orbit">
          {loops.map((seg) => (
            <Band key={seg.spine} seg={seg} fill={glass} glow={id("glow")} />
          ))}
        </g>
        <ellipse cx="100" cy="132" rx="24" ry="18" fill={fill("space")} />
        <ellipse cx="100" cy="132" rx="24" ry="18" fill={fill("rim")} />
        <Band seg={inner} fill={glass} glow={id("glow")} />
        <g className="enti-lift">
          <g className="enti-cross">
            <Band seg={far} fill={glass} glow={id("glow")} />
          </g>
        </g>
        <g className="companion-head">
          <g transform="rotate(-7 100 80)">
            {/* ears: galaxy fill, nebula interior, soft rim instead of an outline */}
            <path
              d={EARS}
              fill={fill("ear")}
              stroke="#e7e4ff"
              strokeWidth="1.3"
            />
            <path d={EAR_INNER} fill={fill("earLight")} opacity=".8" />
            {[1, -1].map((k) => (
              <g
                key={k}
                transform={k === 1 ? undefined : "translate(200 0) scale(-1 1)"}
              >
                <ellipse
                  cx="46"
                  cy="32"
                  rx="7"
                  ry="20"
                  fill={fill("glint")}
                  opacity=".82"
                />
                <path
                  d="M44 21Q49 19 68 31"
                  stroke="#fff"
                  fill="none"
                  strokeWidth="1.2"
                />
                <Star x={57} y={44} r={1.9} color="#fff" />
                <circle cx="60" cy="38" r=".65" fill="#fff" />
                <circle cx="51" cy="51" r=".7" fill="#fff" />
              </g>
            ))}
            <path
              d={EARS}
              fill="none"
              stroke="#cbbcff"
              strokeOpacity=".45"
              strokeWidth=".8"
            />
            <circle cx="56" cy="36" r=".8" fill="#fff" />
            <circle cx="146" cy="34" r=".9" fill="#fff" />
            {/* head: galaxy with layered nebulae, clipped to the head */}
            <path d={HEAD} fill={fill("space")} />
            <g clipPath={`url(#${id("head-clip")})`}>
              <g filter={`url(#${id("blur")})`}>
                <ellipse cx="79" cy="48" rx="34" ry="24" fill={fill("neb-a")} />
                <ellipse
                  cx="137"
                  cy="58"
                  rx="30"
                  ry="22"
                  fill={fill("neb-b")}
                />
                <ellipse
                  cx="78"
                  cy="111"
                  rx="22"
                  ry="14"
                  fill={fill("neb-c")}
                />
              </g>
              {STARS.map(([x, y, r, o]) => (
                <circle
                  key={`${x}-${y}`}
                  cx={x}
                  cy={y}
                  r={r * 0.68}
                  fill="#fff"
                  opacity={o}
                />
              ))}
              <Star x={68} y={104} r={2.6} color="#dfe8ff" />
              <Star x={138} y={70} r={2.2} color="#ffe2f4" />
            </g>
            <path d={HEAD} fill={fill("rim")} />
            <ellipse
              cx="74"
              cy="47"
              rx="16"
              ry="4"
              transform="rotate(-24 74 47)"
              fill={fill("glint")}
              opacity=".8"
            />
            <path
              d="M51 60Q73 26 124 38"
              fill="none"
              stroke="white"
              strokeWidth=".85"
              opacity=".72"
            />
            <g className="enti-face">
              <g filter={`url(#${id("soft")})`}>
                <path
                  d="M100 45L104 53L112 57L104 61L100 69L96 61L88 57L96 53Z"
                  fill="#ffe9ed"
                />
              </g>
              {[70, 130].map((cx) => (
                <ellipse
                  key={cx}
                  cx={cx}
                  cy="98"
                  rx="7"
                  ry="3.6"
                  fill="#ff8fd0"
                  opacity=".045"
                />
              ))}
              <Eyes
                x={100}
                y={84}
                span={50}
                size={1.25}
                core="#ffe2ea"
                color="#fff1f7"
                mouth="cat"
                glow={id("glow")}
              />
            </g>
          </g>
        </g>
        <Marks x={152} y={24} color="#d9c9ff" accent="#ffd2ee" />
      </g>
    </Artwork>
  );
}
