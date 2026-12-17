import type { ZnaUi, ZnaKey } from "./znaControls";
import type { VnaState } from "./state";
export type SoftControl = {
  id: string;
  label: string;
  value?: string;
  active?: boolean;
  disabled?: boolean;
  heading?: boolean;
};
export type SoftLayout = {
  menu: string;
  tab: string;
  tabs: string[];
  rows: SoftControl[][];
  page: number;
};
const button = (
  id: string,
  label = id,
  value?: string,
  active?: boolean,
): SoftControl => ({ id, label, value, active });
const disabled = (label: string, value?: string): SoftControl => ({
  id: "unmodeled:" + label,
  label,
  value,
  disabled: true,
});
const heading = (label: string): SoftControl => ({
  id: "heading:" + label,
  label,
  heading: true,
});
export function znaSofttool(ui: ZnaUi, s: VnaState): SoftLayout | null {
  const trace = ui.traces.find((t) => t.id === ui.activeTrace) ?? ui.traces[0]!;
  const menu = ui.menu === "Electrical Delay" ? "Offset Embed" : ui.menu;
  const tab = ui.softTabs[menu];
  const rows = (...controls: SoftControl[]): SoftControl[][] =>
    controls.map((c) => [c]);
  switch (menu) {
    case "Meas":
      return {
        menu,
        tab: "S-Params",
        tabs: [
          "S-Params",
          "Wave",
          "Ratio Harmonics",
          "Noise Figure",
          "Intermodulation",
          "Gain Compression",
          "Power Sensor",
          "Spectrum",
          "DC Meas",
        ],
        page: 366,
        rows: [
          [disabled("Measurement Menu", "S-Parameters")],
          [disabled("Measurement Setup", "▸")],
          [heading("Measurement")],
          [disabled("S-Parameters", "▾")],
          [disabled("S"), disabled(trace.parameter.slice(1))],
          [
            button("S11", "S11", undefined, trace.parameter === "S11"),
            button("S12", "S12", undefined, trace.parameter === "S12"),
          ],
          [
            button("S21", "S21", undefined, trace.parameter === "S21"),
            button("S22", "S22", undefined, trace.parameter === "S22"),
          ],
          [disabled("All S-Params")],
          [disabled("More S-Params", "▸")],
          [heading("Topology · P1 / P2")],
        ],
      };
    case "Format":
      return {
        menu,
        tab: "Format",
        tabs: ["Format"],
        page: 542,
        rows: [
          [heading("Format")],
          ...[
            ["dB Mag", "Phase"],
            ["Smith", "Polar"],
            ["SWR", "Unwr Phase"],
            ["Lin Mag", "Log Mag"],
            ["Real", "Imag"],
            ["Inv Smith", "Delay"],
          ].map((row) =>
            row.map((label) => {
              const ids: Record<string, string> = {
                "Unwr Phase": "Unwrap Phase",
                Delay: "Group Delay",
              };
              const formats: Record<string, string> = {
                "dB Mag": "log",
                Phase: "phase",
                Smith: "smith",
                Polar: "polar",
                "Unwr Phase": "unwrap",
                Real: "real",
                Imag: "imag",
                Delay: "group-delay",
              };
              return formats[label]
                ? button(
                    ids[label] ?? label,
                    label,
                    undefined,
                    trace.format === formats[label],
                  )
                : disabled(label);
            }),
          ),
          [button("Phase Delay Plot", "Delay Derivation", "Phase Delay ▸")],
          [disabled("Aperture Points", "10")],
          [disabled("Dflt Marker Frmt", "Default ▾")],
        ],
      };
    case "Stimulus":
      return {
        menu,
        tab: "Stimulus",
        tabs: ["Stimulus"],
        page: 637,
        rows: rows(
          button(
            "Start",
            "Start Frequency",
            `${s.start.toFixed(5)} GHz`,
            ui.field === "start",
          ),
          button(
            "Stop",
            "Stop Frequency",
            `${s.stop.toFixed(5)} GHz`,
            ui.field === "stop",
          ),
          button(
            "Center",
            "Center Frequency",
            `${((s.start + s.stop) / 2).toFixed(5)} GHz`,
            ui.field === "center",
          ),
          button(
            "Span",
            "Span Frequency",
            `${(s.stop - s.start).toFixed(5)} GHz`,
            ui.field === "span",
          ),
          button("Source Power", "Power", `${s.power} dBm`),
          disabled("CW Frequency", "6 GHz"),
          disabled("Minimum Rise Time"),
          heading("Stimulus Axis"),
          disabled("Frequency"),
          disabled("Power", "Channel Base Pb ▾"),
        ),
      };
    case "Scale":
      return {
        menu,
        tab: "Scale Values",
        tabs: ["Scale Values", "Scale Coupling", "Zoom"],
        page: 548,
        rows: rows(
          button("Auto Scale", "Auto Scale Trace"),
          button("Auto Scale Diagram", "Auto Scale Diagram"),
          disabled("Auto Scale Diag.", "(Common Scale)"),
          disabled("Ref Value = Marker"),
          button(
            "Scale Division",
            "Scale/Div",
            String(trace.division),
            ui.field === "division",
          ),
          button(
            "Reference Value",
            "Ref Value",
            String(trace.reference),
            ui.field === "reference",
          ),
          disabled("Ref Pos", "7 div"),
          disabled("Max", String(trace.reference + trace.division)),
          disabled("Min", String(trace.reference - 7 * trace.division)),
          disabled("Auto Scale Tr. Cont.", "Off"),
        ),
      };
    case "Pwr Bw Avg": {
      const current = tab ?? "Source Power";
      return {
        menu,
        tab: current,
        tabs: ["Source Power", "Receiver Power", "Bandwidth", "Average"],
        page: current === "Average" ? 653 : current === "Bandwidth" ? 651 : 642,
        rows:
          current === "Average"
            ? rows(
                button(
                  "Averages",
                  "Factor",
                  String(s.averages),
                  ui.field === "averages",
                ),
                button(
                  "Average Toggle",
                  "Average",
                  s.averageEnabled === false ? "Off" : "On",
                  s.averageEnabled !== false,
                ),
                button("Average Reset", "Reset"),
                button("Average Auto", "◉ Auto", undefined, true),
                disabled("○ Reduce Noise"),
                disabled("○ Flatten Noise"),
                disabled("○ Moving Average"),
              )
            : current === "Bandwidth"
              ? [
                  [
                    button(
                      "IF Bandwidth",
                      "Bandwidth",
                      `${s.bandwidth} Hz`,
                      ui.field === "bandwidth",
                    ),
                  ],
                  [disabled("10 Hz")],
                  ...[100, 1000, 10000, 100000].map((v) => [
                    button(
                      `bw:${v}`,
                      v < 1000 ? `${v} Hz` : `${v / 1000} kHz`,
                      undefined,
                      s.bandwidth === v,
                    ),
                  ]),
                  [disabled("IF Filter Analog", "Normal ▾")],
                  [disabled("IF Filter Digital", "Normal ▾")],
                  [disabled("Dynamic BW at Low Freq", "On")],
                ]
              : rows(
                  button(
                    "Source Power",
                    "Power",
                    `${s.power} dBm`,
                    ui.field === "power",
                  ),
                  button(
                    s.rf ? "RF Off All Channels" : "Enable RF (demo)",
                    "RF All Channels",
                    s.rf ? "On" : "Off",
                    s.rf,
                  ),
                  disabled("Start Power", "−20 dBm"),
                  disabled("Stop Power", "0 dBm"),
                  heading("Conv / Source Step Att."),
                  disabled("Src 1 / Src 2", "0 dB / 0 dB"),
                  disabled("Src 3 / Src 4", "0 dB / 0 dB"),
                  disabled("Power Config", "▸"),
                  disabled("ALC Config", "▸"),
                  disabled("ALC", "Off"),
                  disabled("Pwr Premeas Config", "▸"),
                  disabled("Pwr Premeas", "Off"),
                ),
      };
    }
    case "Sweep": {
      const current = tab ?? "Sweep Params";
      return {
        menu,
        tab: current,
        tabs: ["Sweep Params", "Sweep Type", "Sweep Control"],
        page: current === "Sweep Control" ? 683 : 655,
        rows:
          current === "Sweep Control"
            ? rows(
                button("Continuous", "◉ Continuous", undefined, s.continuous),
                button("Single", "◉ Single", undefined, !s.continuous),
                disabled("Controlled Timing", "Off"),
                disabled("Sweeps", "1"),
                button("tb-restart", "Restart Sweep"),
                button("Hold", "Stop Sweep"),
                disabled("Restart Manager", "▸"),
                button("Continuous", "All Channels Continuous"),
                button("Hold", "All Channels on Hold"),
                disabled("Sweep Controller", "Off"),
              )
            : current === "Sweep Type"
              ? rows(
                  button("Linear Sweep", "◉ Lin Freq", undefined, true),
                  disabled("○ Log Freq"),
                  disabled("○ Power"),
                  disabled("○ CW Mode"),
                  disabled("○ Segmented"),
                )
              : rows(
                  button(
                    "Points",
                    "Number of Points",
                    String(s.points),
                    ui.field === "points",
                  ),
                  disabled(
                    "Freq Step Size",
                    `${(((s.stop - s.start) * 1e6) / (s.points - 1)).toFixed(2)} kHz`,
                  ),
                  disabled("Sweep Time", "Auto"),
                  disabled("Auto", "On"),
                  disabled("Meas Delay", "0 s"),
                  disabled("◉ All Partial Measurements"),
                  disabled("○ First Partial Measurement"),
                ),
      };
    }
    case "Cal":
      return {
        menu,
        tab: "Start Cal",
        tabs: ["Start Cal"],
        page: 689,
        rows: rows(
          heading("Cal Active Channel"),
          button("Calibration Setup", "Quick Start Calibration", "▸"),
          button("Calibration Setup", "Configure/Start Calibration", "▸"),
          heading("Calibrate All"),
          disabled("Quick Start Calibrate All", "▸"),
          disabled("Configure/Start Calibrate All", "▸"),
          heading("Power Cal Only"),
          disabled("Scalar Power Cal", "▸"),
          heading("Guided Cal"),
          disabled("Start (Guided)", "▸"),
          heading("Validation"),
          disabled("Cal Validation", "▸"),
        ),
      };
    case "Offset Embed":
      return {
        menu,
        tab: "Offset",
        tabs: [
          "Offset",
          "One-Way Loss",
          "Single Ended",
          "Port Sets",
          "Balanced",
          "Config",
        ],
        page: 875,
        rows: rows(
          button("Electrical Delay", "Overview"),
          button("Next Delay Port", "Port", `Port ${ui.delayPort} ▾`),
          button(
            "Port Delay",
            "Delay",
            `${(ui.portDelays[ui.delayPort] ?? 0).toFixed(4)} ns`,
            ui.field === "delay",
          ),
          disabled("Electrical Length"),
          disabled("Mech. Length"),
          disabled("Permittivity", "1.001"),
          disabled("Velocity Factor", "1"),
          disabled("Adjust Time Gate", "Off"),
          button("Auto Length"),
          disabled("Fixture Compensation", "▸"),
          disabled("Evaluation Range", "▸"),
        ),
      };
    case "File Print":
      return {
        menu,
        tab: tab ?? "Recall Sets",
        tabs: ["Recall Sets", "Trace Data"],
        page: 917,
        rows:
          tab === "Trace Data"
            ? rows(button("Export demo CSV", "Save Trace Data", "CSV ▸"))
            : rows(
                disabled("New"),
                button("Recall File", "Open / Recall", "▸"),
                button("Save File", "Save", "▸"),
                heading("Recent Files"),
                disabled("No File"),
                disabled("No File"),
                disabled("No File"),
                disabled("No File"),
                disabled("No File"),
                disabled("No File"),
              ),
      };
    default:
      return null;
  }
}
export const enabledSoftTabs: Record<string, string[]> = {
  Meas: ["S-Params"],
  Format: ["Format"],
  Scale: ["Scale Values"],
  Stimulus: ["Stimulus"],
  "Pwr Bw Avg": ["Source Power", "Bandwidth", "Average"],
  Sweep: ["Sweep Params", "Sweep Type", "Sweep Control"],
  Cal: ["Start Cal"],
  "Offset Embed": ["Offset"],
  "File Print": ["Recall Sets", "Trace Data"],
};
/** One coordinate map drives Canvas artwork and native front-panel hit targets. */
export function softtoolKeys(layout: SoftLayout): ZnaKey[] {
  const result: ZnaKey[] = [];
  let y = 98;
  layout.rows.forEach((row, r) => {
    const h = row[0]?.heading ? 21 : 34;
    row.forEach((control, c) => {
      if (control.heading) return;
      const w = 101 / row.length;
      result.push({
        id: `soft:${control.id}~${r}-${c}`,
        label: control.label,
        x: 653 + c * w + w / 2,
        y: y + h / 2,
        w: w - 3,
        h: h - 3,
        disabled: control.disabled,
        slot: `${r}-${c}`,
      });
    });
    y += h;
  });
  layout.tabs.forEach((label, i) =>
    result.push({
      id: `soft:tab:${layout.menu}:${label}`,
      label,
      x: 782,
      y: 113 + i * 42,
      w: 49,
      h: 39,
      disabled: !enabledSoftTabs[layout.menu]?.includes(label),
    }),
  );
  return result;
}
