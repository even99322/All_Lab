# Scientific Figure Builder
> Turn an AutoCAD circuit drawing (DXF) into a 3-D device figure: board, dielectric, copper traces, screw holes and vias that go through, plus YIG spheres, coils and sine waves.

## Shortest procedure
1. **Open it.** Database Browser → **Processing** → **Scientific Figure Builder...**. It runs in its own process; a hang or close does not affect other windows. ![](fig_open.png)
2. **Load the DXF.** **Open DXF...** and choose a file saved as "AutoCAD 2013 DXF". Layers are recognised and the 3-D board appears; warnings show under the **Layers** tab. ![](fig_loaded.png)
3. **Add YIG and coils.** **Add YIG**, **Add Coil**, and drag them into place (a YIG sits on the surface below; coils stay under the board). A new item that lands outside the view zooms the view out to show everything. ![](fig_objects.png)
4. **Add a sine wave.** **Add Sine Wave** draws a 3-D wave along the guide (or the board's long side), just above the board. If an upward swing would look like a straight line from the current view (e.g. a front-to-back wave seen from the front), it swings sideways in the board plane instead, so its shape is visible. Drag the line to move it across the board, drag the two square end handles to place its **start** and **end** in 3-D, and drag the round dot on any peak up or down to change that peak's height. ![](fig_wave.png)
5. **Set the view and export.** Drag empty space to turn the view, or use the **View** tab: the **view cube** (click a face, edge or corner to look from there; drag it to turn), **Reset View**, **Fit view**, and **Elevation** / **Rotation** sliders or numbers, then **Export PowerPoint...** or **Export Image...** (see *PowerPoint and image export*). ![](fig_view.png)

## DXF rules
- Save as **AutoCAD 2013 DXF** (other versions warn and may differ).
- **Microstrip (MS)**: `b` board (bottom ground and dielectric), `g` guide (top trace), `h` screw holes (through every layer).
- **Coplanar waveguide (CPW)**: `db` down board (bottom ground and dielectric), `ub` up board (top ground), `g` guide, `h` screw holes, `v` plated vias (purple copper joining the grounds).
- With automatic mapping, any `db`, `ub` or `v` layer means CPW, otherwise MS. Standard layer names are case-insensitive. Drawing units are converted to millimetres for the 3-D view.
- Outlines may be loose lines: ends closer than the tolerance (about 0.002 mm or 2×10⁻⁵ of the drawing size) are joined; nested outlines use the even-odd rule (a ring stays a ring).

## Edit DXF

- In **Edit DXF → 3D layer mapping**, choose MS or CPW and assign your layers to roles. Use **Check contours** before **Apply to 3D**. For a unitless drawing, choose the units in **Layers** first.
- In **Properties → More editing tools → Offset contour**, preview a parallel copy of a line, a straight constant-width polyline, a circle, or an arc. Positive offsets go left along a path or outward for a circle or arc.
- In **Properties → More editing tools → Rectangular array**, enter the row and column counts, including the original, and the X and Y spacing in drawing units.
- With **Aligned dimension**, choose two measurement points and the position of the dimension line. Click the canvas or enter coordinates. The annotation is saved as a DXF dimension entity.
- **Drafting aids (as in AutoCAD, same keys)**: **Object snap (F3)** with **Snap types** (endpoint, midpoint, centre, quadrant, intersection, perpendicular, tangent, nearest; a yellow marker shows which one is found), **Ortho (F8)** (horizontal / vertical only), **Polar (F10)** with an angle step (90°, 45°, 30°, 15°, 10°, 5°; a dotted tracking line appears), **Grid (F7)** and **Snap to grid (F9)** with the grid spacing, and **Dynamic input (F12)**: length < angle next to the cursor. Object snap wins over grid, ortho and polar, as in AutoCAD.
- **Typed points** (the field at the bottom right; typing digits while drawing goes there): `X,Y` absolute, `@ΔX,ΔY` relative, `@L<A` or `L<A` length and angle from the last point, a single number = that distance in the cursor's direction (for Rotate / Scale after the base point: the angle / the factor).
- **Command line** (**Command**, or just start typing letters on the drawing): `L` line, `PL` polyline, `REC` rectangle, `C` circle, `A` arc, `DAL` dimension, `TR` trim, `BR` break, `J` join, `F` fillet, `CHA` chamfer, `M` move, `CO` copy, `RO` rotate, `MI` mirror, `SC` scale, `S` stretch, `O` offset, `AR` array, `ARRAYPOLAR` polar array, `DI` distance, `AA` area, `E` erase, `U` undo, `Z` zoom all, `ZS` zoom to selection. Enter or Space on an empty line repeats the last command; Esc cancels; Delete erases the selection.
- **Selecting several objects**: in **Select**, drag left → right for a window (only what is entirely inside), right → left for a crossing (anything touched), Shift-click adds or removes one. Move, copy, rotate, mirror, scale, polar array, delete and move to layer act on all selected objects.
- **Edits with base points**: **Move** (base → target), **Copy** (base → one target per copy, Enter stops), **Rotate** (base → angle; **Keep source objects** makes a rotated copy), **Mirror** (two points of the axis, any direction; **Keep source objects** on by default), **Scale** (base → factor), **Stretch** (drag a crossing window over the nodes to move, then base → target; arcs and circles move only when entirely inside), **Polar array** (centre, items, fill angle, rotate items). **Measure distance** shows the distance, ΔX, ΔY and angle; **Measure area** shows the area and perimeter of a closed polyline or circle, or of the corners you pick (Enter to finish).
- **Layers**: **Visible** turns a layer on or off, **Locked** keeps its objects from being picked or changed. **Zoom to selection** frames the selected objects; the middle mouse button pans.
- **Save DXF copy** keeps edited entities and the custom layer mapping. Use **Save Figure** for the 3-D view, including objects and camera.

## What the result means
- The **Layers** tab names layers in the interface language with the DXF layer in brackets, e.g. "Guide (g)", "Bottom ground (db)".
- Default thickness: copper **0.032 mm**, dielectric **0.813 mm**, editable per layer in **Layers**; proportions are true. Metal layers look like brushed copper and the YIG is a glossy black sphere by default; colours can be changed per layer and per sphere.
- **Placement**: "On layer below" stacks upwards, "Same level" shares the level below (e.g. CPW guide and top ground), "Through all" (vias). **Move Up / Move Down** change the order.
- Screw holes are cut from every layer; vias are cut from the others and shown purple.
- The view is an orthographic projection — the same calculation as the PowerPoint export, so positions match.

## Options and parameters
- **Selected** tab:
  - Select a YIG or coil and drag any of its 8 handles (4 edges, 4 corners): the object scales uniformly (a sphere stays a sphere, a coil keeps its shape) and the side opposite the handle stays fixed.
  - YIG: radius, height above the surface, sphere colour, **Show spin direction** (off by default), number of spin arrows and spin colour (used when shown).
  - Coil: radius, wire thickness, turns, turn spacing, gap under the board, colour, field arrow and its colour.
  - Sine wave: **Waveform** (**Sine** or **Custom equation**), cycles, phase, **Peak shape**, **Swing** (**Up from the board** or **Sideways (in the board plane)**), line width (pt), dashed, colour. A 3-D wave also has **Height (mm)** (its swing, perpendicular to the start-end line, in the vertical plane) and **Start / End X, Y, Z (mm)** in board coordinates (z = 0 is the underside of the lowest layer; a new wave sits at the top of the stack).
  - **Peak shape**: *Flat* (equal peaks, the default), *Exponential decay*, *Gaussian*, *Standing wave*, or *Custom* (appears once you drag a peak dot; the other peaks keep their height). Changing the cycles or phase re-spaces the peaks; a custom shape is stretched to the new number of peaks.
  - **Custom equation**: type **Equation f(t)**, e.g. `sin(2*pi*3*t)*exp(-2*t)`. `t` runs from 0 at the start to 1 at the end and the result is multiplied by **Height** (so write the equation between −1 and 1). sin, cos, exp, sqrt, abs, pi … are allowed, as are `^`, `|x|`, `π` and LaTeX; only maths is accepted, never code. Switching starts from the sine already drawn. A typo turns the field red with the reason and keeps the last good curve. With an equation, cycles, phase, peak shape and the peak dots are off.
  - Every number box updates the figure while you type or scroll; one continuous adjustment is one undo step.
- **Layers** tab: show, colour, thickness, placement, move up / down.
- **View** tab: view cube, **Reset View**, **Fit view**, elevation (5°–90°, 90° = straight down), rotation (0°–359°) and background colour. On a portrait screen the figure is on top and the tabs below.
- **Undo / Redo** (⌘/Ctrl+Z, ⌘/Ctrl+Shift+Z, up to 60 steps); the Delete key removes the selected object.
- **Save Figure...** writes `.llvfig` (geometry, objects, view); **Open Figure...** continues editing.

## If it does not work
- **No 3-D contours found**: use **Edit DXF** to assign layers to 3-D roles.
- **A layer reports "no closed outline"**: join the ends or edit the points in the DXF editor, then check the contours again.
- **A coil is invisible**: it is under the board and hidden; drag it near the front edge or lower the elevation.
- **Text labels**: figures contain no text; add labels in PowerPoint or a drawing program.
- **"The Figure Builder closed unexpectedly"**: other windows are fine; open it again from **Processing**.
