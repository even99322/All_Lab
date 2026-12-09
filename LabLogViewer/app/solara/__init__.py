"""Solara UI | 日影 — natural light for the interface (phase 1, inside the LabLogViewer Solara copy).

Kept free of LabLogViewer imports so it can later move out as its own SDK:

    light.py      global light state, the three modes and the Solar Cycle (local time)
    engine.py     LightEngine: the one shared light source, transitions, minute updates
    geometry.py   G3 continuous corners
    paint.py      raised / recessed surfaces, directional shadows (L = h * cot(theta))
    style.py      SolaraStyle: Qt widgets drawn with the shared light
    particle_switch.py  the three-state particle light switch
    lab.py        Component Lab (development window)

The light only changes the interface: documents, plots, formulas, images and
exports are never drawn with it.
"""

MODES = ("moonlight", "solar", "daylight")          # left to right on the switch
