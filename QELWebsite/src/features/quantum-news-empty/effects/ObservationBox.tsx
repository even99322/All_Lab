import { useState } from "react";
import { useQuantumText } from "../copy";
import { Stage } from "../visuals";
export function ObservationBox() {
  const [open, setOpen] = useState(false);
  const t = useQuantumText();
  return (
    <>
      <Stage label={t("box")} data-open={open}>
        <ellipse cx="240" cy="227" rx="116" ry="9" className="qe-soft" />
        <path
          d="M130 110 240 148 350 110 350 207 240 245 130 207Z"
          className="qe-glass"
        />
        <path
          d="M240 148V245M130 110 240 72 350 110"
          className="qe-line qe-muted"
        />
        <path d="M139 118 240 152 341 118" className="qe-line" />
        <g className="qe-box-lid">
          <path d="M124 104 240 63 356 104 240 145Z" className="qe-glass" />
          <path d="M136 104 240 68 344 104" className="qe-line" />
          <text x="240" y="113" textAnchor="middle" className="qe-symbol">
            ?
          </text>
        </g>
        <text
          x="240"
          y="195"
          textAnchor="middle"
          className={open ? "qe-box-result" : "qe-box-result qe-hidden"}
        >
          0 Announcements
        </text>
      </Stage>
      <button
        type="button"
        aria-pressed={open}
        className="qe-action"
        onClick={() => setOpen(!open)}
      >
        {t(open ? "close" : "observe")}
      </button>
    </>
  );
}
