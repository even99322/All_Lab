# Desktop pet
> A small companion that lives next to LabLogViewer. It is optional, never locks a scientific function, and closes with the program.

## Shortest path
1. **Open.** **Settings › Desktop Pet**. ![](settings_pet.png)
2. **Adopt.** In **Pets**, press **Adopt this pet** on the Cute Cat, Shiba or Capybara and confirm. The pet appears at the bottom right of the main screen.
3. **Play.** Drag it anywhere, even onto another monitor. Click it for a reaction and to bring LabLogViewer to the front (a click on a sleeping pet only wakes it; dragging never jumps). **Move the mouse over it**: a dark bar appears under the pet with the **panel** button (▦) and your quick actions. Right-click it for **Sleep / Wake up**, **Pet settings…** and **Hide pet**. ![](pet_panel.png)
4. **Hide or show.** Untick or tick **Show the pet** (or right-click the pet → **Hide pet**).  **Keep the pet above all programs** (ticked by default) keeps the pet on screen above every other program, also when you click another program or the desktop is empty. Untick it and ordinary windows can cover the pet. Programs playing full-screen video or slides are never covered by the pet.

## Panel, quick actions and levels
- **Panel** (▦ on the hover bar): the pet's level and your **quick actions**. The **EXP bar** is in **Settings › Desktop Pet**, not next to the pet.
- **Quick actions** are shortcuts to existing windows: YIG Analysis, Export data, 3D Surface, Node / Antinode, Compare traces, Formula, De-background, Show the Browser. Click a slot to run it; use its arrow to change or clear it. Viewer actions run on the Viewer you used last; if no measurement is open the pet says so.
- Slots by level: Lv.1 = 2, Lv.10 = 3, Lv.20 = 4, Lv.30 = 5, Lv.40 = 6, Lv.50 = 8. The first four also appear on the hover bar.
- **EXP comes from normal research.** Base unit = opening a measurement for basic data analysis (10). Opening the program once a day gives less (3). **Operator-type analysis** — the first real operation on a file such as transforms, formula, marks or zoom — gives 1.5× (15). A de-background result gives 2.0× (20). Exports count like basic analysis (10, once per file per day).
- **A finished fit** (new in 1.1.0) pays **half of a measurement on the same kind of curve**, by how many traces it fitted: one trace (a single fit) about **5**, a 41-slice Continuous Fit about **13**, 200 traces or more **20** — never more than a measurement. Single Fit, Continuous Fit, Global Linked Fit, EP and the topic analyses (BIC, GSE, Band Gap) all count; the same fit pays once a day.
- **Streak bonus**: every 10 consecutive days with LabLogViewer opened adds +2 % to all EXP (10 days +2 %, 20 days +4 % …). Missing a day restarts the streak. Settings › Desktop Pet shows the current streak and bonus.
- The same event never pays twice (re-opening the same file, repeating the same export the same day, re-doing the same fit the same day); clicking or dragging the pet gives no EXP; a poor result still counts.
- **A measurement finished in Lab Control** pays when Lab Control hands its files to LabLogViewer — **once per measurement** however many files it wrote (opening those files afterwards pays nothing more). Points follow the **actual measuring time** (pauses excluded): 1 min ≈ 11, 10 min ≈ 15, 1 h ≈ 24, 3 h ≈ 31, 12 h or more 40; a stopped measurement pays for the part it finished. When Lab Control does not open the file (auto-open off, split files) the EXP is recorded **without a window**; if LabLogViewer is closed it is still recorded and shows next time.
- **Remote measurements**: the computer that started the measurement gets **80 %**, the computer that measured gets **20 %**. EXP **stays with the computer** (it lives in this computer's data folder).
- **The daily limit is gradual**: the more you earned today, the smaller each new gain (about 0.6× at first, less and less towards the limit); one day pays at most about 6,667, so **Lv.50 takes at least 15 days**; an ordinary research day every day (about 20 measurements plus analysis) takes about **8 months**. Lv.50 = 100,000 EXP in total. The tally restarts every day.
- Every level-up plays a celebration; Lv.10 / 20 / 30 / 40 / 50 also change the pet's look.
- **Scientific functions are never locked by the level.**

## Backpack, recent research, notifications, dock and dashboard
The panel has five tabs; locked tabs show 🔒 and the level that opens them.
- **Backpack** (Lv.1: 5 items … Lv.50: 50): **Add current measurement**; from **Lv.10** drag files, pictures or text onto the pet. Measurement files are kept as a **reference only** (never copied); pictures and text are stored in `state/pet_backpack/`. **Open**, **Copy** / **Copy all** (pictures, files and measurements are copied **as files**, like in Finder / Explorer, so they paste into a folder or into Word, PowerPoint or chat programs; a single selected picture also pastes as an image; text items stay text), **Export selected…** (never overwrites: a same-name file gets “(2)”), **Remove**, **Clear** (does not delete measurement files).
- **Recent** (Lv.20): measurements, fits, exports and de-background results you worked on; double-click to open; **Pin / unpin** keeps an item at the top.
- **Alerts** (Lv.30): history of finished fits, exports, de-background, level-ups and errors; **Mark all read**, **Clear history**. Essential alerts still pop up on the pet at every level.
- **Dock** (Lv.40): the Quick tab shows backpack, unread alerts and recent items at a glance; the slot arrow menu can move actions left or right.
- **Dashboard** (Lv.50): today / this month / total counts of measurements, operator analysis, external analysis, de-background and exports, research days and total EXP; save and load **presets** of quick actions (e.g. “Morning Measurement”).

## Appearance and growth potions
- **Appearance** (Settings › Desktop Pet): after levelling up you can switch back to any look already unlocked (Lv.1, 10, 20 …). Clips of higher levels are not shown with a lower look.
- The hover bar never gets wider than the pet: extra quick actions stay in the panel.
- **Growth potions** come from the developer as a licence file for this computer (Settings › Diagnostics & About › Licences…). A potion can add EXP, set the pet to a level (up to Lv.50) or give one **re-selection** chance (adopt another regular pet before Lv.50). Each potion is used **once**; installing it again does nothing.

## The adoption rule
- You can adopt **one** pet. A **new** pet becomes available only when your current pet reaches **Lv.50**.
- Pets you adopted before can be brought back at any time (their level is kept).
- Until your pet reaches Lv.50 the other regular pets show **Raise your current pet to Lv.50 first**.

## What the pet does
- Idles, blinks, glances at the mouse cursor now and then (never while asleep), naps after about 3 minutes without mouse movement and wakes when you move the mouse.
- Essential warnings reach the pet at every level and even while it sleeps: an unexpected error makes it jump with a red **!**.
- If you click another program the pet stays where it is; clicking the pet brings the Viewer you used last (or the Browser) to the front, even from another program or when LabLogViewer is minimised.
- The pet is a separate small window owned by LabLogViewer: closing LabLogViewer closes the pet. It does not read or change measurement files; its choice is saved in `state/pet.json` in the data folder.


## Pet pictures
- The pet pictures (about 210 MB) are not in the installer. **Settings › Desktop Pet** shows whether they are installed; **Download pets from the lab NAS…** fetches them (checked after download); adopting waits for them. A chosen pet without pictures offers the download once per run ("Don't ask again" is remembered).

## If it does not work, check
- **The pet disappears when I use another program**: **Settings › Desktop Pet → Keep the pet above all programs** is unticked, or the other program is in full-screen mode (the pet then waits behind it).
- **No pet appears**: **Show the pet** is unticked, or no pet is adopted yet.
- **Adopt this pet is grey**: the reason is written under the pet (usually *Raise your current pet to Lv.50 first*).
