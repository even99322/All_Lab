# Appearance, language and settings
> The pages of Settings: Diagnostics & About, Appearance & Language, Files & Storage, Personalization, Keyboard Shortcuts, 3D & Plots, System performance, Desktop Pet.

## Shortest procedure
1. **Open Settings.** Top menu **Settings** in any window (opens directly, no sub-menu). The list on the left is grouped by situation: **About & Diagnostics** (at the top), **Workspace**, **Plots & Analysis**, **System & Advanced**, **Desktop Pet**; the search field at the top finds any setting. ![](settings_general.png)
2. **Appearance & Language.** **Appearance style**: **Solara light** = **Moonlight (fixed)**, **Solar Cycle (follows time)**, **Daylight (fixed)**, or **Off (Liquid Glass)**. Solara adds **Light intensity**; liquid glass adds **Light or dark**, **Glass quality**, **Thickness**, **Frost** and **Background picture**. Both have **Fade scroll bars when not in use**. Below: **Plots** (**Scientific plot appearance**, **Export plot background**: follow the theme colours or always white), **Language** (English / Traditional Chinese, applied at once), **App icon** and the **Fitting & 3D window icon**. ![](settings_appearance.png)
3. **Files & Storage.** **Data Folder** (see *Data folder*), **Largest data folder (Tag search)** (see *Search Tags in the largest folder*), **Refresh and local copies**: auto refresh (off, every 1 / 2 / 5 s) and the space used by local copies of NAS data, with **Clear** (see *Open and browse a database*).
4. **3D & Plots.** **3D Performance** (Balanced, High Quality, Resource Saving) and **3D Export Style** (Publication, Screen capture). ![](settings_3d.png)
5. **System performance.** **Processor**: **CPU threads** (how many worker threads background work may use; default 75 % of the logical CPUs, at least 1) with the background work budget squares, **Performance Monitor...**; **Graphics (GPU)**: how the 3D and fitting windows draw.

## What the result means
- **Solara** is LabLogViewer's own light-and-shade style and new installs start in **Solar Cycle**: one light decides how light or dark every window is and where its shadows fall, and it follows the time of day. **Liquid glass** is the other style, with refracting glass buttons and toolbars.
- **Background picture** (liquid glass only): choose a picture or GIF, crop it to the screen's shape — **↺ Rotate Left** / **↻ Rotate Right** in the crop window turn it by 90° first — (with a portrait screen connected you are asked whether to crop a portrait version too), and it is shown behind the windows at low opacity (15 % recommended, 5–100 % possible, with a warning above 30 % because text and data get harder to read). The picture stays on this computer. Plots are left alone by default; with **Show the picture over plots too** it becomes the bottom layer of the plot, under curves and colour bars, and exported figures never include it.
- **Scientific plot appearance** changes only the plot area (white suits projectors and print); **Export plot background** decides the background of copied and saved images and can differ from the screen.
- **Performance Monitor...** shows three live curves: *UI lag* (under about 50 ms is smooth), *CPU*, *Memory*, plus where the interface spends its time and the recent stalls; **Copy report** / **Save report...** write a text report (in the data folder's `logs/`). It only observes. See *Performance monitor*.
- **CPU threads** applies at once and is remembered; it only limits parallel background work such as 3D preparation; the 3D window is a separate program and uses half of it (at least 1).
- **Graphics (GPU)**: a non-automatic choice is tried first and falls back by itself if no 3D surface can be drawn or the program ends abnormally.
- **App icon** changes the Dock / taskbar and every window at once; on Windows there is also **Recreate Desktop shortcut** (see *App icon and Windows shortcuts*).
- Every setting is stored in the data folder's `state/settings.json`; the separate 3D, fitting and figure processes follow automatically.

## Other pages
- **Personalization**: your own colours (liquid glass) and icons, see *Personal colours* and *Custom icons*.
- **Keyboard Shortcuts**: the Viewer's single-key shortcuts; search, restore all defaults, export and import. Taking a key another command uses asks whether to replace it or cancel.
- **Diagnostics & About**: version; under the logo the buttons **What's New...** (this version's notes; also shown once after an update), **Check for updates**, **Licences...** (see *Licences*) and, at the bottom, **Beginner Tutorial**; third-party licences, environment information (**Copy** it for the developer), open the log folder, the settings file path, and **Reset all settings...** (backs up first). Your records are kept through updates; when a new version must change a record format it first backs it up in the data folder's `update_backups`.
- **Desktop Pet**: see *Desktop pet*.

## If it does not work, check first
- **Some text is still English**: channel names, parameter symbols and scientific terms (e.g. Magnitude, S21, Hz) stay as they are on purpose.
- **A setting is missing**: use the search field at the top; liquid-glass items (light or dark, thickness, background picture) are hidden while Solara is on, and Solara's light intensity is hidden with liquid glass.
- **The look changed after an update**: Solara is now the default; on the first start you are asked whether to keep Solara or go back to your liquid glass, and you can change it any time in **Appearance & Language**.
