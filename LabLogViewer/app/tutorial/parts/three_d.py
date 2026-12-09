"""Part D — 3D: the de-backgrounded sweep as a surface. Turning it, the view cube, the Z scale, taking the picture.

Like the fitting window, the 3D window usually lives in the analysis process: ``window_steps`` are then played
there (see ``app.tutorial.parts.fitting``)."""

from __future__ import annotations

from app.tutorial.tour import Step

BLOCK = "three_d"


def steps(ctx) -> list[Step]:
    v = ctx.viewer

    def opened() -> bool:
        viewer = v()
        if viewer is None:
            return False
        if ctx.remote_host("three_d") is not None:
            return "3d" in ctx.remote_host("three_d").opened
        window = getattr(viewer, "_three_d_window", None)
        return window is not None and window.isVisible()

    def menu_target():
        viewer = ctx.ensure_viewer()
        return viewer.analysis_tool_button if viewer is not None else None

    opening = Step("d_open",
                   ("打開 3D", "按<b>分析</b>按鈕 › <b>3D Surface</b>：把電流掃描畫成立體曲面。"),
                   ("Open 3D", "Press the <b>analysis</b> button › <b>3D Surface</b>: the current sweep as a surface."),
                   target=menu_target, done=opened, skip=lambda: v().open_3d_window())
    block = window_steps(LocalWindows(ctx))
    for step in block:
        step.remote = BLOCK
    done = Step("three_d_done",
                ("全部完成！", "你已經會轉動 3D、用視角立方體、調 Z 比例、把圖帶走。<br>"
                 "DXF 圖表製作器裡的 3D 也有一樣的立方體。"),
                ("All done!", "You can now turn the 3D view, use the view cube, set the Z scale and take the picture "
                 "out.<br>The 3D in the DXF figure builder has the same cube."),
                button="part_done")
    return [opening, *block, done]


class LocalWindows:
    def __init__(self, ctx):
        self.ctx = ctx

    def three_d_window(self):
        viewer = self.ctx.viewer()
        window = getattr(viewer, "_three_d_window", None) if viewer is not None else None
        return window if window is not None and window.isVisible() else None


def window_steps(windows) -> list[Step]:
    state: dict = {}
    w = windows.three_d_window

    def alive() -> bool:
        return w() is not None

    def cube():
        return w().viewer.surface_view_cube

    def angles():
        return round(float(cube().azimuth), 1), round(float(cube().elevation), 1)

    def turn_target():
        state["angles"] = angles()
        return w().viewer.nd_plot_stack

    def turned() -> bool:
        return angles() != state.get("angles")

    def turn() -> None:
        azimuth, elevation = angles()
        cube().animate_to(azimuth + 40, max(10.0, min(80.0, elevation)))

    def cube_target():
        state["cube"] = False                        # only the cube counts (the last turn may still be moving)
        if not state.get("cube_link"):
            cube().orbit.connect(lambda *_a: state.__setitem__("cube", True))
            cube().view_requested.connect(lambda *_a: state.__setitem__("cube", True))
            state["cube_link"] = True
        return cube()

    def top_view() -> None:
        cube().animate_to(0.0, 90.0)

    def z_target():
        state["z"] = w().viewer.surface_z_scale_slider.value()
        return w().viewer.surface_z_scale_slider

    def z_changed() -> bool:
        return w().viewer.surface_z_scale_slider.value() != state.get("z")

    def bump_z() -> None:
        slider = w().viewer.surface_z_scale_slider
        slider.setValue(min(slider.maximum(), slider.value() + max(1, (slider.maximum() - slider.minimum()) // 5)))

    on = dict(alive=alive, fallback="d_open")
    return [
        Step("d_turn",
             ("轉動", "在曲面上<b>按住左鍵拖曳</b>轉動，<b>滾輪</b>縮放。"),
             ("Turn it", "<b>Drag</b> on the surface to turn it; the <b>wheel</b> zooms."),
             target=turn_target, done=turned, skip=turn, **on),
        Step("d_cube",
             ("視角立方體", "<b>按住立方體拖曳</b>：視角跟著轉。<br><b>點一個面</b>（上、前、右⋯）：直接跳到那個方向看。"),
             ("The view cube", "<b>Drag the cube</b>: the view turns with it.<br><b>Click a face</b> (top, front, "
              "right…): look from that side at once."),
             target=cube_target, done=lambda: state.get("cube", False), skip=top_view, **on),
        Step("d_z",
             ("Z 比例", "拉 <b>Z 比例</b>：曲面拉高或壓扁，起伏小的地方也看得清楚。"),
             ("Z scale", "Move the <b>Z scale</b>: the surface stretches up or flattens, so small features show."),
             target=z_target, done=z_changed, skip=bump_z, **on),
        Step("d_take",
             ("把 3D 圖帶走", "<b>複製</b>按鈕把 3D 圖複製起來（直接貼進簡報），<b>儲存</b>存成圖檔。"),
             ("Take the picture", "The <b>copy</b> button copies the 3D picture (paste it into slides); <b>save</b> "
              "writes a picture file."),
             target=lambda: w().copy_button.parentWidget(), button="next", **on),
    ]
