# The windows and how they connect
> LabLogViewer has several windows; where each opens and what it is for.

## Shortest procedure
1. **Database Browser (first window).** Opens at start: find, preview, star, tag, comment, De-background, Scientific Figure Builder. The **Network Workspace** bar is at the top. ![](windows_browser.png)
2. **Viewer (second window).** Double-click a measurement in the Browser: 1D / 2D plots, panes, formula, marks, export. Each measurement can have its own Viewer. ![](windows_viewer.png)
3. **3D Surface.** Viewer **Analysis → 3D Surface...**; runs in its own process. ![](windows_3d.png)
4. **YIG Mirror Analysis.** Viewer **Analysis → YIG Mirror Analysis...**: fitting, Continuous Fit, Phase / Node; runs in the same separate process as 3D Surface, so fitting never stalls the Viewer. When the Viewer opens another file or closes, the analysis window stays and its fit keeps running (**From Viewer** can no longer bring in a trace); it ends when you close it. While a Network Workspace is in use it stays in the Viewer's process so it can be shared, and the Viewer asks before a file change or close would close it. ![](windows_yig.png)
5. **Others.** **Settings**, **Help** (F1) and **Network Workspace** open from the top menu of any window; **Scientific Figure Builder** from the Browser's **Processing** menu (own process).

## What the result means
- **Portrait screen:** when a window is on a screen that is taller than it is wide (for example a rotated external monitor), every window puts its plot at the top and the settings below in columns: the Browser's quick preview, the Viewer's plot, the 3D surface, the YIG analysis plots and the figure builder's figure all sit in the same place, so the plot never jumps up or down when you switch windows. Plots stay wider than tall, and the bottom 40 px of the window stay empty (the bottom of a portrait screen is usually close to the desk and hard to see). Drag the window to a normal screen and it returns to side by side. It follows the screen, not the window shape, so resizing the window never changes it.
- 3D, YIG Mirror Analysis and the Figure Builder run in their own processes: if one hangs or closes unexpectedly, the other windows keep working and a message appears.
- If any window stops responding for 8 s, a diagnostic report is written automatically (see *General problems*).
- The next start restores the last database and open Viewers.


## The Interfaces menu (other lab programs)
- **Interfaces → Measurement** opens the lab's measurement program, Lab Control. With a Data entry selected in the Browser, Lab Control applies that file's settings to its measurement plan (it asks first, and you can undo it there). An open Lab Control comes to the front; otherwise it is started. You can also drag Data from the Browser list into Lab Control to apply its settings.
- **Interfaces → Time Domain**, **Lab LaTeX**, **Online Paper Library** open those lab tools (the paper library in your default browser, over the lab network or the VPN, whichever answers; see Online Paper Library); an interface not set up yet says so.

## If it does not work
- **Analysis menu is grey**: the Viewer has no data yet.
- **3D or YIG will not open**: the data has a single trace, or (for YIG) no complex S parameter.
