import { requiredCalStandards } from "./state";
import type { VnaState, VnaAction } from "./state";
const portSets = [
  [1, 2],
  [1, 3],
  [1, 4],
  [2, 3],
  [2, 4],
  [3, 4],
  [1, 2, 3],
  [1, 2, 4],
  [1, 3, 4],
  [2, 3, 4],
  [1, 2, 3, 4],
];
export function ZnaCalibrationPanel({
  state: s,
  locked,
  zh,
  onAction,
  onPress,
}: {
  state: VnaState;
  locked: boolean;
  zh: boolean;
  onAction: (a: VnaAction) => void;
  onPress: (id: string) => void;
}) {
  const required = requiredCalStandards(s),
    setup = s.calibration;
  const ready = required.every((v) => s.standards.includes(v));
  const configure = (
    method = setup.method,
    ports = setup.ports,
    connector = setup.connector,
  ) => onAction({ type: "calSetup", method, ports, connector });
  const save = () => {
    const body = JSON.stringify(
      {
        kind: "QEL_CALIBRATION_WORKFLOW_DEMO_NOT_COEFFICIENTS",
        version: 1,
        setup,
        start_GHz: s.start,
        stop_GHz: s.stop,
        points: s.points,
        virtual_standards: s.standards,
        completed: s.calibrated,
      },
      null,
      2,
    );
    const url = URL.createObjectURL(
      new Blob([body], { type: "application/json" }),
    );
    const a = document.createElement("a");
    a.download = "QEL_ZNA_VIRTUAL_CAL_WORKFLOW.json";
    a.href = url;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  return (
    <section
      className="zna-calibration-page"
      aria-label={zh ? "校正設定頁面" : "Calibration workspace"}
    >
      <header>
        <span className="studio-kicker">CHANNEL / CALIBRATION</span>
        <h4>{zh ? "校正設定與標準件" : "Calibration setup and standards"}</h4>
        <p>
          {zh
            ? "這裡演示原廠校正頁的設定與收集流程；不產生真實校正係數。"
            : "This demonstrates calibration setup and collection; it produces no real correction coefficients."}
        </p>
      </header>
      <div className="zna-cal-fields">
        <label>
          {zh ? "校正類型" : "Calibration type"}
          <select
            value={setup.method}
            disabled={locked}
            aria-label="Calibration type"
            onChange={(e) => {
              const method = e.target.value as typeof setup.method;
              configure(
                method,
                method === "osm"
                  ? [setup.ports[0] ?? 1]
                  : method === "trl"
                    ? setup.ports.length >= 2
                      ? setup.ports.slice(0, 2)
                      : [1, 2]
                    : setup.ports.length >= 2
                      ? setup.ports
                      : [1, 2],
              );
            }}
          >
            <option value="tosm">TOSM / SOLT</option>
            <option value="osm">One Port OSM</option>
            <option value="trl">TRL</option>
          </select>
        </label>
        <label>
          {zh ? "校正埠" : "Calibrated ports"}
          <select
            value={setup.ports.join(",")}
            disabled={locked}
            aria-label="Calibration ports"
            onChange={(e) =>
              configure(setup.method, e.target.value.split(",").map(Number))
            }
          >
            {(setup.method === "osm"
              ? [[1], [2], [3], [4]]
              : setup.method === "trl"
                ? portSets.filter((p) => p.length === 2)
                : portSets
            ).map((ports) => (
              <option key={ports.join()} value={ports.join()}>
                Port {ports.join(" + ")}
              </option>
            ))}
          </select>
        </label>
        <label>
          {zh ? "接頭（示範選項）" : "Connector (demo)"}
          <select
            value={setup.connector}
            disabled={locked}
            aria-label="Calibration connector"
            onChange={(e) =>
              configure(setup.method, setup.ports, e.target.value)
            }
          >
            {[
              "Virtual (unspecified)",
              "3.5mm (demo)",
              "2.92mm (demo)",
              "Type N (demo)",
            ].map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </label>
        <div className="zna-cal-kit">
          <span>{zh ? "校正套件" : "Calibration kit"}</span>
          <strong>Virtual ideal standards</strong>
          <small>
            {zh
              ? "示範套件，未指定實驗室實際型號。"
              : "Virtual kit; no installed lab kit is asserted."}
          </small>
        </div>
      </div>
      <div className="zna-cal-window">
        Ch1 · {s.start.toFixed(4)} – {s.stop.toFixed(4)} GHz · {s.points} points{" "}
        <b>
          {s.standards.length} / {required.length}
        </b>
      </div>
      <div className="zna-cal-standards" data-testid="zna-cal-standards">
        {required.map((standard, i) => (
          <button
            key={standard}
            data-zna-option={standard}
            onClick={() => onPress("cal-standard:" + standard)}
            disabled={locked || !s.rf}
            aria-pressed={s.standards.includes(standard)}
          >
            <span>{String(i + 1).padStart(2, "0")}</span>
            <strong>{standard}</strong>
            <small>
              {s.standards.includes(standard)
                ? zh
                  ? "已收集（示範）"
                  : "Collected (demo)"
                : zh
                  ? "量測此標準件"
                  : "Measure standard"}
            </small>
          </button>
        ))}
      </div>
      <div className="zna-cal-actions">
        <button
          onClick={() => onPress("Apply Calibration")}
          disabled={locked || !ready}
        >
          {zh ? "套用虛擬校正" : "Apply virtual calibration"}
        </button>
        <label>
          <input
            type="checkbox"
            checked={setup.correction}
            disabled={locked || !s.calibrated}
            onChange={(e) =>
              onAction({ type: "correction", value: e.target.checked })
            }
          />
          {zh ? "修正流程 ON（示範）" : "Correction workflow ON (demo)"}
        </label>
        <button onClick={save} disabled={locked}>
          {zh ? "保存校正紀錄" : "Save workflow"}
        </button>
        <button onClick={() => onPress("Clear Calibration")} disabled={locked}>
          {zh ? "清除校正" : "Clear calibration"}
        </button>
      </div>
      <p className="zna-cal-status" role="status">
        {setup.method.toUpperCase()} · {s.standards.length} / {required.length}{" "}
        · {s.calibrated ? "DEMO COMPLETED" : "VIRTUAL STANDARDS"}
      </p>
      <small>
        {zh
          ? "換埠、校正類型、接頭或掃頻條件會清除本頁的收集紀錄。修正開關只展示流程狀態，沒有套用未知係數到曲線。"
          : "Changing ports, type, connector or sweep settings clears collected workflow data. The correction toggle changes workflow status; no unknown coefficients are applied to traces."}
      </small>
    </section>
  );
}
