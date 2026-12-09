# Personal colours
> Ready-made colour themes for liquid glass (free), plus your own colours for the light / dark theme, scientific plots and annotation pens (unlock after 10 data operations).

## Shortest procedure
1. **Open it.** **Settings › Personalization › Colours**. The lock status is shown at the top. Colours are for liquid glass only; with Solara the interface colours come from the light, so the page says so and hides the Colours tab. ![](personal_colors.png)
2. **Choose an item.** Five groups on the left: Light theme, Dark theme, Scientific plot — white, Scientific plot — dark, Annotation pens; click an item (e.g. "Accent").
3. **Choose a colour.** On the **colour wheel** (ring = hue, square = saturation and brightness) or type a **Colour code** such as `#1A2B3C`. It applies to all windows at once; changed items get a `*`.
4. **Reset.** **Reset colour / Reset group / Reset all colours**.

## Colour themes (new in 1.1.0)
- At the top of **Settings › Personalization › Colours**, pick a **Dark** and a **Light** theme. No unlock is needed; the change applies to every window at once.
- Dark: Blue Black (the original), Black Orange, Forest, Violet, Wine, Graphite Gold. Light: Classic Light (the original), Mint, Lavender, Peach, Sand, Rose.
- The toolbar glass and the buttons take the theme's own tint, worked out from its colours. With **Settings › Appearance & Language › Plots › Scientific plot appearance** set to **Follow the theme colours**, plots take the theme's colour, in light themes too (a slightly lighter shade of the window); **Always white** stays white, and PDF reports are always white.
- Your own colours below are applied on top of the chosen theme; **Reset** goes back to the theme's colours.

## Unlocking
- Colours are read-only until **10 data operations**; the top says how many remain.
- One operation = real work on a **different** measurement file: placing a Mark, choosing a transform, applying a formula, a Zoom rectangle, or a finished YIG fit. Only opening does not count; repeats on the same file count once; following someone in Network Workspace does not count.
- A licence from the developer can unlock them earlier (see *Licences*). **Icons are never locked.**
- The 10th operation unlocks immediately, without restarting.

## What the result means
- Colours are stored in the data folder's `state/personal.json`.
- A red warning appears when text contrast is too low (< 3:1) to read comfortably.

## If it does not work
- **No Colours tab**: Solara is on; switch **Settings › Appearance & Language** to **Off (Liquid Glass)**.
- **The wheel is grey**: still locked, or a group heading is selected instead of an item.
- **No visible change**: some colours only appear in one theme (dark-theme items need the dark theme).
