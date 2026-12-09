# Open and browse a database
> Choose a folder of measurements; LabLogViewer scans every HDF5 and .nc measurement in the background so you can sort, browse and open them.

## Shortest procedure
1. **Open a folder.** **Open Database** (folder icon, top left) or **File → Open Database...** (⌘/Ctrl+O), and choose a folder with `.hdf5` / `.h5` / `.nc` files (sub-folders are included). ![](db_open.png)
2. **Let it scan.** The status bar first says "Database usable — enriching metadata for N files..." — you can already work — and then "Database metadata ready — N logs". ![](db_scan.png)
3. **(Optional) stop reading.** Opened the wrong folder? Click **Cancel** on the scanning dialog, or **Stop** at the right end of the status bar while metadata is still being read. Reading stops within a moment; files already read stay listed and are cached. ![](db_scan.png)
4. **Find a measurement.** Click a sub-folder in **Folders**; **Data in Folder** lists star, Log name, Date created, Sweep dimension and Tags. The **newest** measurement is at the top by default; click the **Log name** or **Date created** header to sort by name or time, click again to reverse; your choice is remembered. ![](db_list.png)
5. **Open it.** A single click shows it in **Quick Preview** on the right; a **double click** opens it in the Viewer. ![](db_open_viewer.png)

## What the result means
- **Sweep dimension**: "1D · 501" is one trace of 501 points; "2D · 855 × 501" is 855 traces of 501 points.
- **Date created**: Labber's creation time, or the file's modification time when missing. Sorting by time uses it; when creation times read in the background change the order, the list re-sorts and keeps your selection.
- Grey rows are HDF5 files that could not be read as Labber logs; hover to see why.
- Scan results are cached, so reopening a folder is fast.
- **Auto refresh** (default every 2 s, **Settings › Files & Storage**): new, changed and removed measurements appear by themselves; the selection and scroll position stay. Only sizes and times are compared, so it stays light also on shared storage; new folders appear within 30 s. A file Labber is still writing is listed by name and read once it can be. **Reload** (⌘/Ctrl+R) still scans everything at once.
- **Opening data**: the first time a measurement opens in the Viewer it shows as a **2D** heatmap when it has a sweep (1D for a single trace); data you worked on before opens the way you left it.

## Options and parameters
- **Right-click menu**: Star / Unstar, Edit Tags..., Rename File..., Open.
- **New folder**: right-click a folder in **Folders** (or empty space for the top level) → **New Folder...**, or **File → New Folder...** (⌘/Ctrl+Shift+N) for the selected folder. Names cannot contain / \ : * ? " < > | or start with a dot. Empty folders are shown too. If the name is taken you can **Keep Both** ("name (2)") or cancel; an existing folder is never replaced.
- **Rename File...** changes the file name only (the extension is kept); the file's stars, tags, comments, marks and views follow the new name. Close this Data's Viewer first. If another file already has that name you can **Keep Both** (the file gets "name (2)") or cancel; another measurement file is never replaced. Renaming takes a short-lived `.lock` file beside the data file; if another computer is using the file you are told to try again later (a rename is not queued). The list updates that row immediately; a quiet background rescan confirms it shortly after.
- Next time you start, the last database and selection are restored.


## Supported files and where they come from
- **File types**: Labber `.hdf5` / `.h5` and the `.nc` (NetCDF) files of the Lab Control measurement program. Both preview, open in the Viewer and take stars, Tags and comments; Lab Control's raw records `.lm.h5` open read-only.
- **The lab data folder**: **File → Open Lab Data Folder (NAS / VPN)** looks for the NAS on the lab network, then the VPN address (macOS: `/Volumes/ccuqel/數據集散地`, offering to mount it when missing); every place has a time limit, so an unreachable share never freezes the program. The first database dialog opens there too (on a measurement computer: the desktop's 數據集散地).
- **Project folders**: the **Project Folders** button at the bottom of **Folders** raises a panel (press the button again to close it). Its combo chooses a **project folder** (**all projects** or one project); **Recent Parent Folders** below lists the parent folders (databases) opened lately but not open now (5 at most, dropped after 2 months unopened) — one click switches to it; a project with sub-projects adds one more combo per level, wrapping to the next line when narrow. Opening a folder inside a project selects its chain.
- **Very large folders**: the list shows 100 rows at a time and loads more when you scroll to the end, so folders with tens of thousands of files are usable at once.
- **Files on the NAS**: the first read of a file on a NAS / VPN share copies it once to this computer (with progress and **Cancel** after 0.3 s); previews and the Viewer then read the local copy, which is refreshed only when the file changes; stars, Tags and comments still go to the original. **Settings › Files & Storage › Refresh and local copies** shows the space used and **Clear**.
- **NAS index**: on the lab's data folder, file information and quick previews are prepared by the lab server, so large folders open without reading every file; when the server is unreachable the program reads the files itself.
- **Opening from elsewhere**:
  - Drag files or folders from Finder / Explorer **onto any LabLogViewer window**: files open in a Viewer, folders as the database.
  - After a measurement Lab Control hands the file to LabLogViewer, which opens it in a Viewer (the Browser stays where it is).
  - `lablogviewer://` links on the platform's web page ("數據查看") open that file of the lab data folder.
  - With LabLogViewer already running, starting it again or double-clicking a file hands the file to the open program instead of a second copy.

## If it does not work
- **Empty list**: the folder has no `.hdf5` / `.h5` / `.nc`, or scanning is still running; check the status bar.
- **"Could not scan this folder"**: no read permission, or a cloud folder whose files are not downloaded; make sure the files are local.
- **One unreadable file no longer stops the scan**: a file that fails to read (for example a network drive returning an input/output error) is retried a few times, then shown as a grey row while the rest of the folder continues.
- **A grey row**: not a Labber file, or damaged (e.g. an interrupted acquisition).
- **"Database Busy"**: renaming waits until scanning finishes.
- **"In use by another device"** when renaming: another computer holds the file's `.lock`; try again in a moment (a lock older than about 2 minutes is treated as abandoned).
- **A large network folder is slow**: the first scan reads every file's metadata; later openings use the cache.
