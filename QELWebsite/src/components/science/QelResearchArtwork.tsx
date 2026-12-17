import { useId } from "react";
/** Original editorial apparatus illustration, not a circuit/theory schematic. */
export function QelResearchArtwork({
  label,
  description,
}: {
  label: string;
  description: string;
}) {
  const id = useId();
  return (
    <svg
      className="contact-apparatus-art"
      viewBox="0 0 680 520"
      role="img"
      aria-label={label}
      aria-describedby={`${id}-desc`}
    >
      <title>{label}</title>
      <desc id={`${id}-desc`}>{description}</desc>
      {/* Optical table and machining points. */}
      <path
        className="ca-table-edge"
        d="M60 392 430 296 643 400v17L273 513 60 409Z"
      />
      <path className="ca-table" d="M60 392 430 296 643 400 273 496Z" />
      <g className="ca-table-holes">
        {[0, 1, 2, 3].flatMap((row) =>
          [0, 1, 2, 3, 4, 5].map((col) => (
            <ellipse
              key={`${row}-${col}`}
              cx={153 + col * 62 + row * 18}
              cy={396 - col * 15 + row * 25}
              rx="2.8"
              ry="1.5"
            />
          )),
        )}
      </g>
      {/* A small analyzer / DC rack gives context without simulated readings. */}
      <g data-art-part="instruments">
        <path
          className="ca-side"
          d="M66 297 95 285 221 315 190 327v95l31-13v-94L95 285v95L66 394Z"
        />
        <path className="ca-instrument" d="M66 297 190 327v95L66 392Z" />
        <path className="ca-screen" d="M79 314 142 330v39l-63-16Z" />
        <path
          className="ca-display-line"
          d="m86 333 12 3m6 2 15 4m-33 5 40 10"
        />
        <g className="ca-port">
          <circle cx="156" cy="375" r="4" />
          <circle cx="177" cy="380" r="4" />
        </g>
        {[0, 1].map((i) => (
          <g key={i} transform={`translate(0 ${-i * 34})`}>
            <path className="ca-instrument" d="M72 277 191 306v27L72 304Z" />
            <path className="ca-screen" d="m84 287 41 10v9l-41-10Z" />
            <circle className="ca-port" cx="170" cy="314" r="3" />
          </g>
        ))}
      </g>
      {/* Rigid frame with upper and lower electromagnet housings. */}
      <g data-art-part="electromagnet">
        <path className="ca-base" d="m256 368 152-40 111 46-151 42Z" />
        <path
          className="ca-side"
          d="m256 368 112 48v13l-112-48Zm112 48 151-42v13l-151 42Z"
        />
        <path
          className="ca-frame"
          d="m263 120 16-4v246l-16 4Zm208-34 17-4v249l-17 4Z"
        />
        <path className="ca-frame-top" d="m262 116 207-54 34 16-207 54Z" />
        <path
          className="ca-side"
          d="m262 116 34 16v15l-34-16Zm34 16 207-54v15l-207 54Z"
        />
        <path
          className="ca-housing"
          d="m303 130 103-27 76 32v51l-103 29-76-33Z"
        />
        <path className="ca-top" d="m303 130 103-27 76 32-103 29Z" />
        <path className="ca-side" d="m379 164 103-29v51l-103 29Z" />
        <path className="ca-pole" d="M354 195v29c0 15 66 15 66 0v-29Z" />
        <ellipse className="ca-pole-top" cx="387" cy="195" rx="33" ry="11" />
        <path
          className="ca-housing"
          d="m306 318 103-27 76 32v43l-103 29-76-33Z"
        />
        <path className="ca-top" d="m306 318 103-27 76 32-103 29Z" />
        <path className="ca-side" d="m382 352 103-29v43l-103 29Z" />
        <path className="ca-pole" d="M354 288v26c0 15 66 15 66 0v-26Z" />
        <ellipse className="ca-pole-top" cx="387" cy="288" rx="33" ry="11" />
      </g>
      {/* CPW, independent sample support, and one small YIG. */}
      <g data-art-part="waveguide">
        <path
          className="ca-board-edge"
          d="m216 268 240-62 106 43v7l-240 63-106-44Z"
        />
        <path className="ca-board" d="m216 268 240-62 106 43-240 63Z" />
        <path
          className="ca-conductor"
          d="m227 272 110 28 212-54m-306 18 93 25 191-49m-274 18 82 23 168-44"
        />
      </g>
      <g data-art-part="sample-stage">
        <path className="ca-stage" d="m279 242 28-7 43 17-28 8v40l-43-17Z" />
        <path className="ca-pole-top" d="m279 242 28-7 43 17-28 8Z" />
        <path className="ca-rod" d="m326 249 39-10" />
        <circle
          className="ca-yig"
          data-art-part="yig"
          cx="369"
          cy="238"
          r="5.5"
        />
        <circle className="ca-highlight" cx="367" cy="236" r="1.5" />
      </g>
      <g className="ca-cable" fill="none" strokeLinecap="round">
        <path d="M156 375C135 421 201 436 221 387S212 305 224 270" />
        <path d="M177 380C197 459 586 471 590 342S561 270 554 251" />
      </g>
      <g className="ca-fine" fill="none">
        <path d="m273 126 205-53m-172 272 73 31m-65-236 58 25m-41 17 32 14" />
        <path d="M282 174v48m193-90v31" />
      </g>
    </svg>
  );
}
