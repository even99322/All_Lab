# Convert .nc ⇄ Labber .hdf5
> Turn Lab Control .nc files into .hdf5 files Labber can open, or Labber .hdf5 files into .nc — many at once.

## Shortest procedure
1. **Pick the files.** In the Browser select one or more Data (Ctrl/⌘ or Shift to select several), right-click → **Convert to Labber .hdf5...** or **Convert to Lab Control .nc...**. Or use **File → Convert**; in a Viewer, **File → Convert** starts with the open file.
   Choosing files from **File → Convert** opens the picker in the folder you chose files from last time (remembered for a month, until you pick another), otherwise in the Browser's current folder.
2. **Choose where to save.** By default next to each original file, or in a folder you choose (remembered as soon as you choose it). The name stays, only the extension changes; when that name is taken _2, _3 … is added — **no file is ever overwritten**.
3. **Click Convert.** Each file is listed with ✔ where it was saved, ✘ why it failed, or ⚠ what to keep in mind. Files saved inside the open database appear in the list automatically. **Do not open the files being converted** (originals or outputs) while it runs — a note above the progress bar says so; it protects against two programs writing one file. ![](convert_dialog.png)

## To Labber .hdf5
- **Writer**:
  - **Automatic** (default): uses the **Labber API** (the same route Lab Control uses for Labber export) when a Labber Python environment is found, otherwise **Built-in**.
  - **Labber API**: always Labber's own code. Set **Labber Python** (default `C:\LocalEnvs\Labber環境_venv\Scripts\python.exe`, the same as Lab Control).
  - **Built-in**: no Labber needed; writes the layout the Labber API writes (Channels, Step list, Log list, Data, Traces, Tags, Instrument config).
- **Axis order**: Labber's first Step-list channel is the inner (fastest) loop. The converter puts the .nc's inner axis first, so every cell of a 2D / 3D sweep lands in the right place in Labber.
- **Traces** (e.g. S21 vs Frequency) become Labber traces (complex stays complex); the frequency axis is stored as start + step. When it is not evenly spaced you get a ⚠: Labber shows an evenly spaced axis, LabLogViewer still reads the exact frequencies.
- The instrument settings snapshot goes to **Instrument config**.
- **Stars and Tags come along**: the new file's Tags = the file's own Tags (minus those you removed in the Browser but not yet written back) + the Browser's Tags; the star follows a change not yet written back, otherwise either side having a star gives a star.

## Import into Labber Database
Lab Control .nc files become Labber logs inside a Labber database, so Labber's own Log Browser opens them.
1. **Open it.** Browser **File → Import into Labber Database...**, the Browser's context menu on selected .nc files, or the Viewer's **Convert ▸ Import into Labber Database...**.
2. **Choose the data.** **Data to import:** **Add Files...** / **Add Folder...** add .nc files, folders or ZIPs (or drag them in); **Remove** drops the selected ones.
3. **Choose the database.** **Labber database folder:** a folder that already has a `Database.hdf5`, or **New Database...** to start one — remembered as soon as you choose it, also if you close the window without importing; **Project prefix:** goes in front of the project name.
4. **Click Import.** Every measurement becomes a Labber log in the database's year / month / Data_MMDD folder and is registered in `Database.hdf5`. Afterwards use **Open in Browser** or **Show Folder**; when the target is the Browser's open database, its list refreshes by itself.

- **Same name**: you are asked **Replace**, **Skip This File** or **Keep Both** (the new file gets a _1 suffix). **Skip This File** is remembered; with **Skip files I skipped before (no question when the name is taken)** ticked (default) those files are skipped silently next time; **Clear Skip List** empties the list.
- **Copy each file to this computer first and verify the result** (recommended on the NAS): convert locally, write back, then check it once more — safer on an unsteady network.
- **Resume**: skips files already imported and verified (same inputs and folder), so a stopped import continues where it left off.
- **NAS-friendly**: short network drops are retried (up to 5 times, longer each time); NAS shares without HDF5 file locking work; files that cannot be converted are skipped with the reason, the batch carries on.
- **Sync Labels...** re-reads every log to update projects and labels; "Rebuild" also removes projects / labels whose files are gone.
- Backups of `Database.hdf5` go to the hidden `.labber-converter-backups` folder in the database (the last 5 only).
- Stars and Tags come along too (see above); while importing keep the source files and this database closed in other programs (Labber, Lab Control).

## To .nc
- Lab Control's NetCDF layout (labcontrol-nc/1): one coordinate per swept axis, the trace axis as its own coordinate, complex values stay complex. Opens in Lab Control, LabLogViewer and Python's `xarray.open_dataset(file, engine="h5netcdf")`.
- Labber's instrument settings and fixed step channels go to the file's `labcontrol` attribute (snapshot); LabLogViewer's Metadata shows them.
- An unfinished 1D measurement converts the recorded points (⚠); an unfinished multi-axis one cannot be placed point by point and is reported as failed.

## If it does not work
- **Labber Python not found**: "Labber API" was chosen but the path is wrong or that Python cannot `import Labber`. Choose Automatic or Built-in, or pick the right python.exe under **Labber Python**.
- **Cannot open**: the file is not a format LabLogViewer reads, or it is still being written.
