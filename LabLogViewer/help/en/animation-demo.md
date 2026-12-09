# Animation Demo (Beta)
> Measurements and fit results as animations of how the signal moves through the sample: pulse propagation, waves in a band gap, EP energy exchange and the Riemann surface, GSE multi-point interference.

## Shortest procedure
1. **Open it.** With data open in the Viewer, choose **Analysis › Animation Demo (Beta)…**. The window opens in its own process (like fitting and 3D), so the Viewer stays responsive. ![](anim_open.png)
2. **A Pulse (measurement only).** The first tab uses the current channel: choose the **View** (single trace / sweep map / 3D surface), set the **Pulse centre**, **Pulse bandwidth** and **Window function**, and press **Play**. ![](anim_pulse.png)
3. **B, C, D (fit results).** Finish the fit first, then press **Send to Animation Demo** in its result: EP fit (with the §5 map fit) → C; Topic Analysis › Band Gap (Bloch dispersion ticked) → B; Topic Analysis › Giant Spin Ensemble → D. Or press **Load Result…** under the tab to read a result file exported earlier.
4. **Play and export.** The play bar: **Play / Pause**, **Restart**, step (◀ ▶), the time slider, **Speed**, **Loop**; Space plays, ← → steps. **Export Video…** (MP4 / GIF), **Export Frame…** (PNG / PDF); **Export background** beside them chooses **White** (default) or **Same as the screen**, **Export Data…** (the numbers of the current frame as CSV).

## What every picture is based on
- A label in the top-left corner of every figure, also in exported videos: green "From the measurement" = a mathematical transform of the data only; orange "Model simulation" = what the fitted model looks like, not a direct observation.
- B, C and D only read finished fits and analyse nothing again; the read-out gives the fit quality (χ²_red or R²) and verdict, with a warning when the fit is poor.

## A Pulse
- A Gaussian pulse through the complex S21: output = inverse Fourier transform of S21(f) × pulse spectrum. The envelope is drawn (the GHz carrier is far too fast).
- **Single trace**: time moves on; see the main pulse arrive, echoes from the ends and the ringing of resonances. **Sweep map**: delay × sweep axis, played along the sweep. **3D surface**: time × sweep × amplitude.
- Read-out: peak delay, energy through, time resolution ≈ 1/bandwidth, time window = 1/frequency step.
- A phase is needed (complex channel); magnitude-only channels cannot be used.
- **Reflection**: pick a reflection channel (with S21 the input port's S11 is chosen by itself); the transmitted and reflected pulses are drawn one above the other on one clock, the sweep maps side by side.
- **Compare with trace**: tick it and enter a second trace; both play side by side in step (e.g. at the EP and away from it).

## B Band gap
- With the cell matrices of the Bloch fit, a unit wave comes in on the left, the right end is matched, and the voltage is worked out at every point of the N cells.
- **Single frequency**: the wave over one period with its envelope; in a gap it dies out within a few cells (Im(k·a) Np per cell), in a pass band it runs through. **Frequency sweep**: the decay length as the frequency crosses a band edge. **Pulse**: a wide-band pulse — pass-band parts go through, gap parts are reflected. **3D surface**: position × frequency × |V|.
- Below: the dispersion, red = model gaps, dots = measured stop bands.

## C EP energy exchange and Riemann surface
- The same Hamiltonians as the EP §5 fit: **Zeros** (H_RZ, the EP measured) or **Poles** (H_res, free decay). Starting with only YIG 1 excited, see how the energy is shared between the two modes (shared decay removed).
- Change the **Detuning Δ21** (**Go to EP**) and the **Loss γ2 of YIG 2** (**Fitted value**): at the EP there is no oscillation and the sharing slowly evens out; off the EP the energy trades back and forth or one mode outlives the other, depending on whether the real or the imaginary parts of the eigenvalues split.
- **Compare with Δ21**: tick it and enter a second detuning; both play side by side on one clock (e.g. at the EP and away from it).
- **Riemann surface**: the two eigenvalue sheets and a pair of points going around the EP; one loop swaps the eigenvalues, two bring them back.

## D GSE interference
- With the coupling points of the GSE fit (strength, delay, phase): every point sends a wave both ways, and the square of their sum on the right (and on the left) is κ_rad(f).
- Drag the frequency or press **Darkest frequency** to see where the waves cancel (dark state). With two GSEs and the coupling model, the read-out gives g, Γ_coll and the topology.
- Positions are delays (ns); the order and mirror image of the points cannot be told from the linewidth, so one arrangement is drawn.

## Frequently asked questions
- **Is the animation an observation?** No. A is a mathematical transform of the measurement (no model); B, C and D simulate the fitted model. The label always says which.
- **Why does an echo in A appear at negative time?** It comes later than the time window (1/frequency step) and wraps around; the read-out warns. Measure with a smaller frequency step.
- **Why no total energy for the zeros in C?** H_RZ describes the reflection zeros (the time-reversed case of coherent perfect absorption), not a free evolution; only the sharing between the modes is meaningful. Switch to **Poles** for the real decay.
- **Why does the pulse in B look messy?** When the pulse bandwidth reaches into a gap, transmitted and reflected parts overlap; put the **Frequency** in the middle of a pass band and reduce the **Pulse bandwidth**.
- **Why "Beta"?** It is a new feature; the pictures and calculations may still change with feedback.
