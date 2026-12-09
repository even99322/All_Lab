# Window layout: General / Topic Analysis
> The YIG Mirror Analysis window has two kinds of analysis. Every step shares the data strip and the step row at the top; the plots are in the middle with the results (parameter table and fit report) below, this step's settings pull out from the left, and the bottom bar holds its actions. Every former control is still there, in a new place.

## Quick steps
1. **Choose the kind.** Top left: **General Analysis** (single, continuous, phase / Node and global linked fits; the full tool set) or **Topic Analysis** (data & calibration, EP, BIC / dark state, Giant Spin Ensemble, Band Gap).
2. **Choose a step.** Click it in the step row under the data strip; the small buttons at the right of that row switch this step's views (for example **Data Preview** / **Fit Results** in Single Fit).
3. **Set and run.** This step's settings are in the **Settings** panel on the left: **⚙** at the left edge pulls it out or puts it away, **📌** pins it beside the plots or lets it float over them (close it with **✕**). When it floats, drag its **Settings** title strip to move it anywhere over the plots and drag its right or bottom edge to resize it; the place is remembered. It starts pulled out and pinned, and the window remembers your choice; run, cancel, fitted → initial and export are in the bottom action bar, in the same place for every step. ![](yig_layout.png)

## Where things moved
| Before | Now |
|---|---|
| Left **DATA** (S parameter, sweep axis, axis scale, slice, frequency start / stop, full range, points, preview follows fit range) | **Data strip** at the top (shared by every General Analysis step) |
| Left **PREPROCESSING** | **Preprocessing** button in the data strip, opens below it |
| Left **FIT MODEL**, **FIT SETTINGS** | General Analysis › Single Fit › Settings panel |
| Left **SINGLE FIT** buttons | Single Fit action bar; **Save / Load Settings** under **Settings & Output** (top right) |
| Left **OUTPUT** | **Settings & Output** (top right) |
| Left **CONTINUOUS FIT SETTINGS** | Continuous Fit › Settings panel; **Start**, **Cancel** and progress in the action bar |
| **Continuous Fit** tab buttons (Selected Fit → Initial, Preview Selected Slice, Load CSV, Clear, Export CSV) | Continuous Fit action bar |
| **Phase / Node** tab: PHYSICAL MAPPING, PHASE LINE, coarse detector, PHASE-LINKED CONTINUOUS FIT | Phase / Node › Settings panel; main buttons in the action bar |
| **Phase / Node** tab: GLOBAL LINKED FIT | Global Linked Fit › Settings panel and action bar |
| **EP** tab | Topic Analysis › EP (standard analysis and single-trace refinement, unchanged) |
| Pen at the tab row corner | Top right |
| **Parameter Table** and **fit report** under the plots | Still under the plots, side by side at full width (the table scrolls sideways when needed) |

- The tab row is hidden; the window still jumps to the right step by itself (for example to **Fit Results** after a fit).
- When the plot area is wide and short, the data preview puts the 2D map and the slice side by side; when it gets taller they stack again, so neither is squashed.
- Drag the splitters between plots and results, and between the table and the report.
- Plot tools work like the Viewer: one tool row per view (**Pointer**, **Move**, **Drag to Share**, **Zoom box**, plus **View All**, **Copy**, **Save**) acts on every plot of that view; the matplotlib row above each plot is gone. **Back / Forward**, **Subplots** and **Customize** are in each plot's right-click menu.
- Hovering a plot shows the cursor readout at the right of the tool row: `x = … GHz    y = …    z = … dB` (z is the 2D map's value there; units come from the axis labels), like the Viewer's X / Y / Z readout.

## The export window and the summary report
Every export of the fitting tool (Export Result CSV, continuous fit, location results, global linked fit, Export Summary Report, the EP export) first opens a small **Export** window:
- **Folder**: where the output goes; blank uses fit_results beside the source data.
- **Common name** (optional): when filled, every output goes into a folder of that name and every file name starts with it (e.g. `SampleA_0828_General_fit_report.pdf`).
- **Report language**: shown for the summary report and the EP export only, 中文 or English; it starts as the program language and either can be chosen in either interface. If it differs from the language of the analysis, the report is translated sentence by sentence; nothing is analysed again and the numbers and plots stay the same.
- The bottom line shows the path that will be written; the three answers are remembered for next time. An existing file name gets _2, _3 … instead of being overwritten.

The former **Settings & Output** row is gone: the two automatic-save boxes and **Save / Load fit settings** are in the export window; automatic saves use the folder and name last given there.

Every step's action bar has **Export Summary Report…**, which writes one folder:
- **The summary PDF**: first how the results are computed (data and range, how the model decides the fit mode, parameter bounds and fixed parameters, the least-squares settings, weights, how errors and χ²_red are computed), then the single, continuous and global linked fit results of this session with their plots.
- `csv/` with each step's table and `images/` with each step's plots.

Every PDF report is on white (plots too), and every page ends with "LabLogViewer fitting tool".
