import "./private-lab.css";

/** One switch for extra detail inside the tools (replaces the Basic/Advanced layer). */
export function AdvancedToggle({
  on,
  onChange,
  zh,
}: {
  on: boolean;
  onChange: (on: boolean) => void;
  zh: boolean;
}) {
  return (
    <div className="private-lab-advanced">
      <button type="button" aria-pressed={on} onClick={() => onChange(!on)}>
        <span aria-hidden="true" />
        {zh ? "顯示進階細節" : "Show advanced details"}
      </button>
      <small>
        {zh
          ? "完整參數、矩陣與複數振幅、參數掃描與 CSV"
          : "Full parameters, matrices and complex amplitudes, scans and CSV"}
      </small>
    </div>
  );
}
