export function ZnaFileGuide({
  zh,
  topic,
  canContinue,
  locked,
  onContinue,
}: {
  zh: boolean;
  topic: "save" | "recall" | "overview";
  canContinue: boolean;
  locked: boolean;
  onContinue: () => void;
}) {
  return (
    <section
      className="zna-file-guide"
      aria-label={zh ? "File 儲存與載入說明" : "File save and recall guide"}
    >
      <span className="studio-kicker">FILE / ON THE INSTRUMENT</span>
      <h4>
        {zh
          ? "保留設定，下次接著量測。"
          : "Keep a setup for your next measurement."}
      </h4>
      <div className="zna-file-guide__items">
        <article data-selected={topic === "save" || undefined}>
          <strong>Save</strong>
          <p>
            {zh
              ? "在實機儲存目前的量測設定，例如掃頻頻段、點數、功率、平均、Trace、Phase Delay 顯示格式與 Electrical Delay 補償。需要保留校正資料時，確認實機的校正資料儲存選項。"
              : "Save the instrument’s current frequency range, points, power, averaging, traces, phase-delay display and electrical-delay compensation. To retain calibration data, check the instrument’s calibration-data save options."}
          </p>
        </article>
        <article data-selected={topic === "recall" || undefined}>
          <strong>Open / Recall</strong>
          <p>
            {zh
              ? "在實機載入先前儲存的設定，恢復對應的掃頻、Trace、延遲補償，以及檔案中包含的校正資料。載入後仍要確認接線、量測條件與校正是否適用。"
              : "Load a saved instrument setup to restore its sweep, traces, delay compensation and any included calibration data. Afterwards, check the connections, measurement conditions and calibration applicability."}
          </p>
        </article>
      </div>
      <p className="zna-file-guide__note">
        {zh
          ? "這一項是功能說明，不需上傳、下載或選擇電腦檔案。"
          : "This is an explanation only. No computer file needs to be uploaded, downloaded or selected."}
      </p>
      {canContinue && (
        <button
          type="button"
          disabled={locked}
          data-vna-cue="true"
          onClick={onContinue}
        >
          {zh ? "我了解，繼續教學" : "Understood, continue"} →
        </button>
      )}
    </section>
  );
}
