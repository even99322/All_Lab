# Five-minute start
> From a folder of measurement files to a curve on screen, a mark on it, and the plot in your slides.

## Shortest procedure
1. **Open a database.** In the first window (Database Browser), click the folder icon **Open Database** at the top left and choose a folder with Labber `.hdf5` files. ![](start_open.png)
2. **Preview.** Click a measurement in the middle list; **Quick Preview** on the right draws it at once. ![](start_preview.png)
3. **Open the Viewer.** Double-click it to open the Viewer (second window); on the left choose the **Y Axis** and **Transform**, e.g. Magnitude with dB. ![](start_viewer.png)
4. **Read a point.** Toolbar **Mark Tool** → **Point Mark** → **Add** → click the curve; its X and Y are listed on the left. ![](start_mark.png)
5. **Into your slides.** Press ⌘C (Windows: Ctrl+C) on the plot and paste into your slides, or use **Drag-to-Share** to drag it in. ![](start_copy.png)

## Beginner tutorial (follow the light)
One real round on **simulated data** made on the spot: the glowing spot is what to click next, and only it takes clicks; the card has **Back / Skip this step / End tutorial**.
- Start: the **graduation-cap** button on the right-hand rail of Help (second from the top), or **Beginner Tutorial**, the last button under the logo in **Settings › Diagnostics & About**. Choose **中文介紹** or **English introduction** (the tutorial's language only; the interface stays as it is), then **Everything from the start** or one part. A new install asks once at the first start.
- Four parts: **Home** (folders, preview, tags, finding by tag, de-background) → **Viewer** (zoom, cuts, 2D to 1D, several traces, transforms and the phase delay, formulas, panes, output, view presets) → **Fitting** (single, continuous, Phase / Node, Global, report) → **3D** (turning, the view cube, Z scale, output). Each part ends with **Stop here**; finished parts are ticked.
- When the tutorial ends the simulated data is deleted, and the folder, tags, stars, view presets and every other setting are as they were before.

## Next
- 2D sweeps: set **Plot Mode** to 2D; see *2D heatmaps and line cuts*.
- Finding data: see *Stars and Tags*.
- Fitting resonances: see *Fit one trace*.
- Look: LabLogViewer's own light-and-shade style **Solara** is the default; you can switch to liquid glass in **Settings › Appearance & Language** (see *Appearance, language and settings*).
- Press **F1** in any window to open its help page (**Shift+F1** in a Viewer, where F1–F4 pick the plot tools).

## Reading this Help
- **Folders** (the default look): every topic is a folder; click one and its guides come out as a stack of cards. Scroll (or press ↓ / Space) and each card stops at the top while the next one slides over it; the covered cards shrink a little, so the pile and the bar on the right show how far you are. Click a picture to see it full size; **Esc** returns to the folders.
- The **tabs** under the search field list the topics; click one to see its guides and jump straight to any of them. The search field searches every guide in both languages.
- **Bookmarks**: every card has a bookmark tab on its right edge; click it to bookmark the card (the tab turns the topic colour). Folders holding bookmarks show small tabs on their papers. The **Bookmarks** button on the right (with the count) pulls every tagged card out of its folder into one stack; click a card to go back to where it lives. Bookmarks are kept on this computer only.
- Buttons on the right: **All topics**; **Bookmarks**; **Show as a list / as folders** (the same guides as a list of pages with folding sections — the guide you are reading stays open); **Copy all guides for an AI assistant** (one click puts every guide plus a short description of what is open now — version, system, open windows; never data, paths or user names — on the clipboard); **Export for AI** (preview and save it as a file).

## Your data is safe
LabLogViewer only reads measured values. Everything you do (marks, fits ...) is stored in a separate folder; the exceptions are comments, Tags and stars, which go into the file's own comment field, `Tags` list and `star` attribute, the places Labber uses (see *Data safety*).

## If it does not work
- **Empty list**: no `.hdf5` / `.h5` in the folder, or still scanning; see the status bar.
- **Double-click does nothing**: grey rows cannot be read.
- **⌘C does nothing**: click the plot first.
