# Light switch, button spring, glass scroll bars
> How the interface moves, and why it never gets in the way.

## Shortest procedure
1. **Light switch (Solara).** The three-way switch in the Browser toolbar: **Moonlight**, **Solar Cycle**, **Daylight** from left to right. Switching sends the particles inside it to their new place, then a band of light sweeps across every open window with the new light; switching again before it ends continues from where the particles are, never from the start. ![](motion_ripple.png)
2. **Theme ripple (liquid glass).** With liquid glass, the appearance button in the Browser toolbar switches light / dark; the new look spreads as a circle from the button you pressed, and from the centre in other open windows.
3. **Button spring.** A held button shrinks to 96 %; when released it springs back with a small overshoot and shows its new state at once.
4. **Glass scroll bars.** Scroll bars float over the content; under the mouse the handle widens so it is easy to grab. **Settings › Appearance & Language** can fade them when not in use. ![](motion_scroll.png)
5. **Splitters.** The bars between panes are faint and thin at rest (a shallow groove in Solara); under the mouse they get their colour and width back, and while dragged they look like an object you picked up.

## What the result means
- The new look is applied before the animation starts; the sweeping light or the circle is only a picture of the old look on top that ignores mouse and keyboard, so everything works during the animation.
- The button spring is drawn on top of the button too; clicks and shortcuts work as usual.
- Liquid glass uses **Thickness** and **Frost** in **Settings › Appearance & Language**.
- With the system's "reduce motion" on, the sweep is skipped.
- Because scroll bars float, about 12 px at the right / bottom edge of a table sit under them (like macOS's own scroll bars).

## If it does not work, check first
- **Animations stutter on a slow computer**: they do not affect function; to turn them off set the environment variable `LABLOGVIEWER_DISABLE_EFFECTS=1` (theme ripple, button spring) or `LABLOGVIEWER_DISABLE_GLASS=1` (plain frosted glass).
- **A scroll bar covers the last column**: scroll the table a little to the left, widen the window, or turn fading off so the bar stays beside the content.
