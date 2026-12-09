"""Part C — fitting: YIG Mirror Analysis on the de-backgrounded sweep. Single fit, continuous fit, the Phase / Node
and Global steps, the report.

The analysis window usually runs in the separate analysis process: the steps inside it (``window_steps``) are then
played there (``app.gui.three_d_process`` → ``run_block``) while this process waits; in-process they run here.
"""

from __future__ import annotations

from app.tutorial.tour import Step

BLOCK = "fitting"


def steps(ctx) -> list[Step]:
    v = ctx.viewer

    def fitting_open() -> bool:
        viewer = v()
        if viewer is None:
            return False
        if ctx.remote_host("fitting") is not None:
            return "fitting" in ctx.remote_host("fitting").opened
        return any(w.isVisible() for w in viewer._yig_fitting_windows.values())

    def open_fitting() -> None:
        v()._open_yig_fitting_window()

    def menu_target():
        viewer = ctx.ensure_viewer()
        return viewer.analysis_tool_button if viewer is not None else None

    opening = Step("f_open",
                   ("打開擬合", "按<b>分析</b>按鈕 › <b>YIG Mirror Analysis</b>：擬合視窗打開，拿 Viewer 這筆資料來擬合。"),
                   ("Open the fitting", "Press the <b>analysis</b> button › <b>YIG Mirror Analysis</b>: the fitting "
                    "window opens on the Viewer's data."),
                   target=menu_target, done=fitting_open, skip=open_fitting)
    block = window_steps(LocalWindows(ctx))
    for step in block:
        step.remote = BLOCK
    done = Step("fitting_done",
                ("擬合完成！", "你已經會單條擬合、連續擬合，也知道 Phase / Node、Global 與報告在哪裡。<br>"
                 "上方的 <b>{topic}</b> 是主題分析（EP、GSE、Band Gap⋯），用法一樣。"),
                ("Fitting done!", "You can now fit one trace and all of them, and know where Phase / Node, Global and "
                 "the report are.<br><b>{topic}</b> at the top holds the topic analyses (EP, GSE, Band Gap…), used the "
                 "same way."),
                button="part_done")
    return [opening, *block, done]


class LocalWindows:
    """The analysis window of this process (in-process mode)."""

    def __init__(self, ctx):
        self.ctx = ctx

    def fit_window(self):
        viewer = self.ctx.viewer()
        if viewer is None:
            return None
        shown = [w for w in viewer._yig_fitting_windows.values() if w.isVisible()]
        return shown[-1] if shown else None


def click_when_ready(get_button, tries: int = 60) -> None:
    """Skip for the user: press the button as soon as it can be pressed (the data may still be loading)."""
    from PySide6.QtCore import QTimer

    try:
        button = get_button()
    except (AttributeError, RuntimeError):
        return
    if button is None:
        return
    if button.isEnabled():
        button.click()
    elif tries > 0:
        QTimer.singleShot(250, lambda: click_when_ready(get_button, tries - 1))


def window_steps(windows) -> list[Step]:
    """The steps inside the analysis window (``windows.fit_window()``); played here or in the analysis process."""
    state: dict = {}
    w = windows.fit_window

    def alive() -> bool:
        return w() is not None

    def controller():
        return w().fit_controller

    def data_target():
        spin = w().spin_idx
        if spin.maximum() > 10 and abs(spin.value() - (spin.maximum() + spin.minimum()) / 2) < 10:
            spin.setValue(spin.minimum() + 5)          # away from the anticrossing: one resonance in the trace
        return w().data_strip

    def guess_target():
        state["guessed"] = False
        if not state.get("guess_link"):
            w().btn_guess.clicked.connect(lambda *_a: state.__setitem__("guessed", True))
            state["guess_link"] = True
        return w().btn_guess

    def fit_target():
        state["fitted"] = controller().fit_result
        return w().btn_fit

    def fitted() -> bool:
        result = controller().fit_result
        return result is not None and result is not state.get("fitted")

    def step_button(key: str):
        return lambda: w()._steps[key]["button"]

    def on_step(key: str):
        return lambda: w().step() == key

    def show(key: str):
        return lambda: w().show_step(key)

    def batch_done() -> bool:
        batch = controller().batch
        return bool(batch.records) and w().btn_batch.isEnabled() and not w().btn_batch_cancel.isEnabled()

    def report_target():
        buttons = getattr(w(), "report_buttons", [])
        return buttons[3] if len(buttons) > 3 else w()

    on = dict(alive=alive, fallback="f_open")
    return [
        Step("f_intro",
             ("擬合視窗", "左邊是<b>四個步驟</b>：1 {single_fit} → 2 {continuous} → 3 {phase_node} → 4 {global_fit}。<br>"
              "上面是資料列與圖，下面是參數表與擬合報告。"),
             ("The fitting window", "On the left the <b>four steps</b>: 1 {single_fit} → 2 {continuous} → 3 {phase_node} → "
              "4 {global_fit}.<br>Above: the data row and the plots; below: the parameter table and the report."),
             target=lambda: w()._nav_pages["general"], button="next", **on),
        Step("f_data",
             ("選資料", "資料列選<b>哪一條 trace</b>與<b>頻率範圍</b>（也可以在圖上拖曳選範圍）；"
              "這裡先選了遠離反交叉的一條，只有一個共振。"
              "<br>模型已經預設好（<b>S11_single</b>：一個共振）；要換模型按 {model_library}。"),
             ("Choose the data", "The data row chooses <b>which trace</b> and the <b>frequency range</b> (or drag on "
              "the plot); a trace away from the anticrossing is chosen here, with one resonance.<br>A model is ready "
              "(<b>S11_single</b>: one resonance); {model_library} changes it."),
             target=data_target, button="next", **on),
        Step("f_guess",
             ("自動猜初值", "按 <b>{auto_guess}</b>：從資料猜出每個參數的起點（共振頻率、線寬、延遲⋯）。"),
             ("Starting values", "Press <b>{auto_guess}</b>: a starting point for every parameter from the data "
              "(resonance, linewidth, delay…)."),
             target=guess_target, done=lambda: state.get("guessed", False), skip=lambda: click_when_ready(lambda: w().btn_guess), **on),
        Step("f_fit",
             ("開始擬合", "按 <b>{start_fit}</b>：幾秒後擬合曲線疊在資料上，標題寫著 R²。"),
             ("Fit", "Press <b>{start_fit}</b>: in a few seconds the fitted curve lies on the data, R² in the title."),
             target=fit_target, done=fitted, skip=lambda: click_when_ready(lambda: w().btn_fit), **on),
        Step("f_result",
             ("看結果", "下面的<b>參數表</b>是擬合值與誤差，旁邊是完整的<b>擬合報告</b>（{copy_report} 可以複製）。"),
             ("The result", "Below, the <b>parameter table</b> holds the fitted values and errors; beside it the full "
              "<b>fit report</b> ({copy_report} copies it)."),
             target=lambda: w().right_splitter, button="next", **on),
        Step("f_batch",
             ("連續擬合", "點 <b>2 {continuous}</b>：每一條 trace（每個電流）都擬合一次。"),
             ("Continuous fit", "Click <b>2 {continuous}</b>: every trace (every current) is fitted."),
             target=step_button("batch"), done=on_step("batch"), skip=show("batch"), **on),
        Step("f_batch_run",
             ("全部擬合", "按 <b>{start_batch}</b>：參數隨電流的變化畫出來，共振頻率在反交叉的地方彎開。"),
             ("Fit them all", "Press <b>{start_batch}</b>: each parameter is drawn against the current; the "
              "resonance bends away at the anticrossing."),
             target=lambda: w().btn_batch, done=batch_done, skip=lambda: click_when_ready(lambda: w().btn_batch), **on),
        Step("f_phase",
             ("Phase / Node", "點 <b>3 {phase_node}</b>：從連續擬合的結果找相位節點（YIG 鏡像分析用）。"),
             ("Phase / Node", "Click <b>3 {phase_node}</b>: phase nodes from the continuous fit (for the YIG mirror "
              "analysis)."),
             target=step_button("phase"), done=on_step("phase"), skip=show("phase"), **on),
        Step("f_global",
             ("Global Linked Fit", "點 <b>4 {global_fit}</b>：所有 trace 一起擬合，共用的參數只有一個值。"),
             ("Global Linked Fit", "Click <b>4 {global_fit}</b>: all traces fitted together, shared parameters with one "
              "value."),
             target=step_button("global"), done=on_step("global"), skip=show("global"), **on),
        Step("f_report",
             ("報告", "每一步都有 <b>{report}</b>：一個資料夾，裡面有 PDF（白底）、表格與圖。"),
             ("The report", "Every step has <b>{report}</b>: one folder with a PDF (white pages), the "
              "tables and the plots."),
             target=report_target, button="next", **on),
    ]
