import type { calculateCpa } from "../research-experience/state";
import {
  linearSamples,
  scanCpa,
  type CpaScanParameter,
} from "../../physics/models/cpa/observables";
export type CpaState = ReturnType<typeof calculateCpa>;
export type ScanAxis = Exclude<CpaScanParameter, "omega">;
export function parameterScan(state: CpaState, axis: ScanAxis) {
  const max =
    axis === "relativePhase"
      ? 2 * Math.PI
      : axis === "inputAmplitudeRatio"
        ? 2
        : 2 * Math.PI * 6e6;
  return scanCpa(state.result.config, axis, linearSamples(0, max, 401));
}
export function scanCsv(scan: CpaState["scan"]) {
  const unit =
    scan.parameter === "omega" || scan.parameter === "gammaInternal"
      ? "rad/s"
      : scan.parameter === "relativePhase"
        ? "rad"
        : "1";
  return [
    "model_id,model_revision,config_revision,parameter,parameter_unit,value,absorption_fraction,port1_output_power,port2_output_power,total_output_power,incident_power",
    ...scan.points.map(({ value, result: r }) =>
      [
        r.modelId,
        r.modelRevision,
        r.configRevision,
        scan.parameter,
        unit,
        value,
        r.absorptionFraction ?? "",
        r.port1OutputPower,
        r.port2OutputPower,
        r.outgoingPower,
        r.incidentPower,
      ].join(","),
    ),
  ].join("\r\n");
}
export function downloadScan(scan: CpaState["scan"]) {
  const url = URL.createObjectURL(
    new Blob([scanCsv(scan)], { type: "text/csv;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = `qel-cpa-${scan.parameter}-r${scan.configRevision}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}
