# 1D plots, traces and transforms
> Choose X / Y channels, step between traces, show complex data as Magnitude, Phase or dB, and compare several traces at once.

## Shortest procedure
1. **Open a measurement.** Double-click it in the Browser, or use **File → Open** (⌘/Ctrl+O) in the Viewer. **Plot Mode** starts at **1D Plot**. ![](v1d_open.png)
2. **Choose axes and transform.** **PLOT SETTINGS** on the left: **X Axis** (usually Frequency), **Y Axis** (e.g. VNA - S21), **Transform** (Magnitude, Phase, Real, Imaginary ...). **Plot in dB** and **Unwrap Phase** are in the **Fixed Rotation** box below: Plot in dB (Magnitude) shows 20·log10|S|, Unwrap Phase (Phase) removes ±π jumps. ![](v1d_axes.png)
3. **Step through traces.** The Log Entries table under the plot has one row per trace (one sweep point); click a row, press ↑ / ↓, or type a number in **Sweep (jump to entry)** — the same number as **Trace current / total** in the title and **#** in the table (counted from 1). ![](v1d_traces.png)
4. **Overlay several traces.** Shift-click selects a block, ⌘/Ctrl-click adds or removes one. Selected traces are drawn together; **Trace Colors** chooses Sequential (graded), Distinct or Single Color; the status shows "N selected · M visible". ![](v1d_overlay.png)
5. **Manage the overlay with the TRACES buttons.** Bottom right of the Viewer; the buttons are icons, rest the mouse on one to read its name. Left to right: **Clear Ref** (star, clears the reference trace marked in the Ref column), **Remove** (takes the current trace out of the overlay), **Save...** (stores the current overlay under a name), **Rename...** and **Delete** (act on the saved overlay chosen in the box below), and **Load** (arrow, right of that box: restores the chosen saved overlay). ![](v1d_trace_buttons.png)

## What the result means
- **Magnitude** is linear |S|; with **dB** it is 20·log10|S|. Both are display choices; the data is unchanged.
- **Phase** is shown in degrees or radians; **Unwrap Phase** joins 2π jumps between neighbouring points, which shifts absolute values by multiples of 2π — keep that in mind when comparing phases of different traces.
- Each trace is one row of the Log Entries table; its columns (e.g. Average Current) are that trace's sweep values.
- If only part of the sweep was acquired, the status says "Partial acquisition: N / M sweeps shown".

## Options and parameters
- **Fit when switching traces.** Each automatic axis follows the plotted traces. A zoomed or manually fixed axis keeps its range. Right-click and choose **View All** to restore automatic fitting on both axes.
- **Transform and saved transforms**: the **Transform** list holds the built-in **Real**, **Imaginary**, **Magnitude**, **Phase** and **IQ Transform** (X / Y become I / Q), followed by the ones you saved. **Save as Transform...** stores the current X / Y / transform under a name, applied later from the same list; only saved ones can be **Updated**, **Renamed** or **Deleted**, the built-in ones cannot. Saved ones are kept on this computer and offered for every Data; on a file with other channels (e.g. S11 instead of S21) they use that file's channel. Going from a saved one or IQ back to a plain transform restores the previous X / Y.
- **View Preset**: on the pane row, before **Sync Trace** (in 2D that place shows Colormap instead). Remembers the whole Viewer state (mode, axes, ranges, panes, marks ...): save with the disk icon, pick from the list, update or delete beside it.
- **Show Data Points**, **Point Size** (Auto / Manual): draw every measured point as well as the line.
- Custom transforms: use or manage them from the **Transform** list; they only affect the display.
- To rescale X or Y (e.g. x/1e9, 20·log10|y|) see *Formula*.

## If it does not work
- **The Y list lacks a channel**: it may not be a vector trace; for log channels (one value per sweep) use 2D or put it on the X axis.
- **"cannot be plotted against each other"**: X and Y vary over different things (one per sweep entry, the other within a trace). Pick two axes from the same domain.
- **Phase looks like a saw tooth**: tick **Unwrap Phase**, or the frequency points are too sparse.
- **dB shows -inf or gaps**: |S| has zeros or non-finite values; those points are left empty.
- **Too many overlaid traces**: select fewer, or switch **Trace Colors** to Distinct.
