# 2D heatmaps and line cuts
> Draw a whole sweep as a heatmap, set the colour map and colour range, and look at one profile with X / Y line cuts.

## Shortest procedure
1. **Switch to 2D.** With a swept measurement open, set **Plot Mode** in the toolbar to **2D Plot**. ![](v2d_mode.png)
2. **Choose Z, X, Y and the transform.** **PLOT SETTINGS** on the left: **Z** the channel to colour (e.g. VNA - S21), **X** usually Frequency, **Y** the sweep parameter (e.g. Average Current); **Transform** Magnitude, Magnitude (dB), Phase ... ![](v2d_axes.png)
3. **Adjust the colours.** In 2D the pane row shows **Colormap** (where View Preset is in other modes) (default LabLog BWR; also CoolWarm, bwr, viridis, plasma, inferno, magma, gray); the **Range** line is minimum – maximum: typing a value makes the range manual; **Auto** returns to the automatic range (ignoring a few extreme points) and **Full** uses the data's whole minimum to maximum; or drag the end handles on the colour bar. ![](v2d_color.png)
4. **Look at a profile.** The crosshair reads X / Y / Z under the mouse; the toolbar **Show** button → **Show X Cut** or **Show Y Cut** opens a profile window, and with **Follow main plot** ticked it follows the crosshair. ![](v2d_cut.png)
5. **Swap X and Y.** Press the small ⇅ button beside the **Y** label (Swap X / Y) to turn the heatmap through 90° (transpose it): the two axis choices exchange places, so Frequency × Average Current becomes Average Current × Frequency, and the colours, Z range and transform stay the same. Press it again to go back. X Cut / Y Cut and Marks follow the new axes. ![](v2d_swap.png)

## What the result means
- Each row is one trace (one Y value); the colour is that point's Z value after the transform; the colour bar gives values and units.
- **X Cut**: Y fixed, Z against X (that trace's 1D plot). **Y Cut**: X fixed (e.g. one frequency), Z against the sweep parameter.
- The colour range only changes the colour mapping, not the data. A narrow range brings out weak signals, but values outside it are clipped to the end colours.
- Non-finite values (NaN, Inf) are left blank.

## Options and parameters
- **Auto Range** recomputes the colour range from the current data. It covers the 1st to the 99th percentile (like Labber, 1 % outliers dropped at each end), so a few extreme pixels (for example the noise spikes of a d/dx map) no longer squeeze the map into one colour. A **Magnitude (dB)** map (with no Operation on top) only drops the top 1 % and keeps the true minimum, so a resonance dip keeps its full depth. For **d/dx** and **y-<y>** maps the range is centred on zero only when the data really has both signs of similar size; a one-sided derivative (for example 0 to -0.3) keeps its own range instead of being forced symmetric.
- The **Range** minimum / maximum boxes accept any size of number, including scientific notation such as `1.2e-4`. Your typing is applied when you press Enter or leave the box, so deleting a digit never rewrites the box to 0.0000 half-way through editing. The arrow keys step by one tenth of the current value.
- Cut windows: **Always on top** keeps them above other windows; the cut position is saved in View Presets.
- Marks (Point Mark, Range, Crosshair ...) and local analysis also work in 2D; see *Marks and local analysis*.
- For 3D surfaces or waterfalls use **Analysis → 3D Surface...** (see *3D Surface*).
- Exporting 2D numbers writes the full valid grid (see *Copy, save and export*).


## Colormaps and smooth display
- Every entry of the **Colormap** list shows its ramp: besides LabLog BWR, CoolWarm, bwr, viridis, plasma, inferno, magma and gray there are RdBu, seismic, Spectral, cividis, turbo and jet.
- **Reverse Current Colormap** flips the current map (its name gets `_r`).
- **Custom Colors...** builds a map from 2–3 colours; the last 6 custom maps stay in the list. The 3D surface and the Browser's quick preview use the same list, and saved view presets bring them back.
- **View → Smooth 2D Heatmap**: an axis with fewer than 1024 samples (or uneven spacing) is drawn smoothly interpolated on screen; read-outs, cuts and exports still use the measured samples. It applies to every open plot.

## If it does not work
- **No 2D option or an empty plot**: the measurement has a single trace (no sweep); use 1D.
- **"Cannot build 2D surface"**: X or Y is not a regular grid, or X and Y are the same dimension; choose other axes.
- **Almost one colour everywhere**: an extreme value stretches the range; press **Auto**, type a range, or use dB.
- **The cut does not follow**: tick **Follow main plot** and move the mouse over the heatmap.
