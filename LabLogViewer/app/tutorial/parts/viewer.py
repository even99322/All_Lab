"""Part B — Viewer: the de-backgrounded current sweep. Zoom, read-out, cuts, 2D → 1D, several traces, transforms,
the phase delay, formulas, several panes, output and view presets."""

from __future__ import annotations

from PySide6.QtCore import Qt

from app.tutorial.context import Context
from app.tutorial.tour import Step


def steps(ctx: Context) -> list[Step]:
    state = ctx.state.setdefault("viewer", {})
    v = ctx.viewer                                   # the Viewer is looked up each time (it may be reopened)

    def viewer_alive() -> bool:
        return v() is not None

    def intro_target():
        box = getattr(ctx.browser, "_debackground_dialog", None)     # the de-background dialog is done with
        try:
            if box is not None and box.isVisible():
                box.close()
        except RuntimeError:
            pass
        viewer = ctx.ensure_viewer()                  # closed half way: opened again
        return viewer.mode_stack if viewer is not None else None

    # -- zoom --
    def view_2d():
        return v().plot_2d_widget.view_box

    def zoom_target():
        if v().mode_combo.currentIndex() != 1:
            v().mode_combo.setCurrentIndex(1)
        (x0, x1), (y0, y1) = view_2d().viewRange()
        state["span"] = (abs(x1 - x0), abs(y1 - y0))
        return v().plot_interaction_controls.btn_zoom

    def zoomed() -> bool:
        (x0, x1), (y0, y1) = view_2d().viewRange()
        span = state.get("span", (0, 0))
        return abs(x1 - x0) < 0.9 * span[0] or abs(y1 - y0) < 0.9 * span[1]

    def zoom_in() -> None:
        (x0, x1), (y0, y1) = view_2d().viewRange()
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        view_2d().setRange(xRange=(cx - (x1 - x0) / 4, cx + (x1 - x0) / 4),
                           yRange=(cy - (y1 - y0) / 4, cy + (y1 - y0) / 4), padding=0)

    # -- 1D, traces --
    def sweep_target():
        state["sweep"] = v().entry_spin.value()
        return v().entry_spin

    def several() -> bool:
        return v().trace_selection.selected_count > 1

    def pick_several() -> None:
        entries = v().log_entries
        for row in range(min(3, entries.row_count())):
            entries.select_row(row, Qt.KeyboardModifier.ControlModifier if row else Qt.KeyboardModifier.NoModifier)

    def individual_target():
        check = v().plot_config_1d.show_individual_check
        if check.isChecked():                         # already on: off first, so the user turns it on
            check.setChecked(False)
        return check

    def back_to_one() -> None:
        v().log_entries.set_check_mode(False)
        v().log_entries.select_row(v().log_entries.current_row())

    # -- transform, phase delay --
    def transform_target():
        state["transform"] = v().transform_combo.currentText()
        return v().transform_combo

    def to_phase() -> None:
        combo = v().transform_combo
        index = combo.findText("Phase")
        combo.setCurrentIndex(index if index >= 0 else (combo.currentIndex() + 1) % combo.count())

    def delay_target():
        state["delay"] = False
        if not state.get("delay_link"):
            ctx.connect(v().plot_config_1d.phase_delay_auto.clicked, lambda *_a: state.__setitem__("delay", True))
            state["delay_link"] = True
        return v().plot_config_1d.phase_delay_auto

    # -- formula --
    def pane_state():
        return v()._pane_states.get(v()._active_pane_id)

    def formula_on() -> bool:
        s = pane_state()
        return bool(s is not None and s.formula_enabled and s.x_formula)

    def type_formula() -> None:
        v().x_formula_edit.setText("x/1e6")
        if not v().formula_enable_button.isChecked():
            v().formula_enable_button.click()
        v()._apply_formula_inputs()

    def formula_off() -> bool:
        s = pane_state()
        return bool(s is not None and not s.formula_enabled)

    def switch_off() -> None:
        if v().formula_enable_button.isChecked():
            v().formula_enable_button.click()
        v()._apply_formula_inputs()

    # -- panes --
    def two_panes() -> bool:
        return v()._pane_count(v().pane_layout_combo.currentText()) > 1

    def make_two() -> None:
        from app.gui.multi_pane import TWO_SIDE

        v().pane_layout_combo.setCurrentText(TWO_SIDE)

    def second_pane():
        frames = getattr(v(), "_pane_frames", {})
        return frames.get(2) or v().mode_stack

    def other_transform() -> str:
        other = 1 if v()._active_pane_id != 1 else 2
        s = v()._pane_states.get(other)
        return s.transform_name if s is not None else ""

    def panes_differ() -> bool:
        return v()._active_pane_id != 1 and v().transform_combo.currentText() != other_transform()

    def change_pane_transform() -> None:
        combo = v().transform_combo
        for i in range(combo.count()):
            if combo.itemText(i) != other_transform():
                combo.setCurrentIndex(i)
                return

    # -- view preset --
    def presets() -> int:
        try:
            return len(v().named_view_store.list_names(v().experiment.data_identity))
        except Exception:  # noqa: BLE001
            return 0

    def preset_target():
        state["presets"] = presets()
        return v().save_view_preset_button

    def save_preset() -> None:
        payload = v()._named_view_payload()
        if payload is not None:
            v().named_view_store.save(v().experiment.data_identity, "Tutorial", payload)
            v()._update_view_preset_controls()

    on = dict(alive=viewer_alive, fallback="v_intro")
    return [
        Step("v_intro",
             ("這是 Viewer", "去背景後的電流掃描畫成 <b>2D 色圖</b>：橫軸頻率、縱軸電流，顏色是 |S21|。"
              "<br>旁邊是<b>設定面板</b>（直式螢幕時在圖的下方）。"),
             ("This is the Viewer", "The de-backgrounded current sweep as a <b>2D map</b>: frequency across, current "
              "up, colour |S21|.<br>Beside it is the <b>settings panel</b> (under the plot on a portrait screen)."),
             target=intro_target, button="next"),
        Step("v_zoom",
             ("放大", "選<b>放大工具</b>，在圖上<b>框選</b>一塊（例如反交叉的地方）。"),
             ("Zoom in", "Choose the <b>zoom tool</b> and <b>drag a box</b> on the plot (around the anticrossing, "
              "say)."),
             target=zoom_target, done=zoomed, skip=zoom_in, **on),
        Step("v_readout",
             ("讀值與回到全部", "滑鼠移到圖上，這裡即時顯示 <b>X / Y / Z</b>。<br>要回到全部：在圖上按<b>右鍵 › "
              "{view_all}</b>。"),
             ("Read values, see it all again", "Move the mouse over the plot: <b>X / Y / Z</b> show here.<br>To see "
              "everything again: <b>right-click › {view_all}</b> on the plot."),
             target=lambda: v().plot_2d_widget.coord_label, button="next", **on),
        Step("v_cuts",
             ("剖面", "按<b>剖面按鈕</b>：X 與 Y 剖面視窗打開，在色圖上點一下，就看到那一點的橫、直兩條曲線。"),
             ("Cuts", "Press the <b>cut button</b>: the X and Y cut windows open; click the map to see both curves "
              "through that point."),
             target=lambda: v().cuts_button, done=lambda: v().cuts_button.isChecked(),
             skip=lambda: v().cuts_button.click(), **on),
        Step("v_to1d",
             ("2D 轉 1D", "把<b>模式</b>切到 1D：一次看一條 trace（一個電流）的曲線。"),
             ("2D to 1D", "Switch the <b>mode</b> to 1D: one trace (one current) at a time."),
             target=lambda: v().mode_combo, done=lambda: v().mode_combo.currentIndex() == 0,
             skip=lambda: v().mode_combo.setCurrentIndex(0), **on),
        Step("v_sweep",
             ("換一條 trace", "改 <b>Sweep</b> 的數字（或按 ↑ ↓）：換到另一個電流的 trace。"),
             ("Another trace", "Change the <b>Sweep</b> number (or press ↑ ↓): the trace of another current."),
             target=sweep_target, done=lambda: v().entry_spin.value() != state.get("sweep"),
             skip=lambda: v().entry_spin.setValue(v().entry_spin.value() % v().entry_spin.maximum() + 1), **on),
        Step("v_multi",
             ("同時看多條", "在 Trace 清單按住 <b>Shift</b>（連續）或 <b>⌘ / Ctrl</b>（跳著選）點幾條：多條一起畫。"
              "<br>按住 Shift 時會出現<b>勾選框</b>，可以一條條勾。"),
             ("Several at once", "In the Trace list hold <b>Shift</b> (a range) or <b>⌘ / Ctrl</b> (one by one) and "
              "click a few: they are drawn together.<br>Holding Shift shows <b>tick boxes</b> to tick them one by "
              "one."),
             target=lambda: v().log_entries, done=several, skip=pick_several, **on),
        Step("v_individual",
             ("每一條分開畫", "勾 <b>{show_individual}</b>：每一條用自己的顏色畫出來（不勾時只畫作用中的那條與平均）。"),
             ("Each on its own", "Tick <b>{show_individual}</b>: each trace in its own colour (unticked: the active one "
              "and the average)."),
             target=individual_target,
             done=lambda: v().plot_config_1d.show_individual_check.isChecked(),
             skip=lambda: v().plot_config_1d.show_individual_check.setChecked(True), **on),
        Step("v_esc",
             ("回到單條", "按 <b>Esc</b>：回到只有作用中的那一條。"),
             ("Back to one", "Press <b>Esc</b>: back to the active trace alone."),
             target=lambda: v().log_entries, done=lambda: v().trace_selection.selected_count == 1,
             skip=back_to_one, **on),
        Step("v_transform",
             ("換算", "<b>轉換</b>選單切換 幅度 / 相位 / 實部 / 虛部：選 <b>Phase</b> 看相位。"),
             ("Transform", "The <b>transform</b> menu switches magnitude / phase / real / imaginary: choose "
              "<b>Phase</b>."),
             target=transform_target, done=lambda: v().transform_combo.currentText() != state.get("transform"),
             skip=to_phase, **on),
        Step("v_delay",
             ("相位延遲", "樣品座的延遲讓相位一路斜下去。按<b>相位延遲</b>的 <b>{auto}</b>：算出延遲並扣掉，"
              "相位大致變平（共振附近的起伏是樣品本身的）。"),
             ("Phase delay", "The sample holder's delay makes the phase slope down. Press <b>{auto}</b> of the "
              "<b>phase delay</b>: the delay is worked out and taken off, and the phase mostly flattens (the swing "
              "at the resonance is the sample's own)."),
             target=delay_target, done=lambda: state.get("delay", False),
             skip=lambda: v().plot_config_1d.phase_delay_auto.click(), **on),
        Step("v_formula",
             ("公式", "公式把軸換算成你要的單位：在 <b>x =</b> 輸入 <b>x/1e6</b>（Hz → MHz），"
              "按 <b>{enable_eq}</b>。<br>y 也可以，例如 <b>y*2</b>；空白表示不變。"),
             ("Formulas", "Formulas convert an axis: type <b>x/1e6</b> in <b>x =</b> (Hz → MHz) and press <b>{enable_eq}</b>.<br>y works too, e.g. <b>y*2</b>; blank leaves the axis unchanged."),
             target=lambda: v().formula_controls, done=formula_on, skip=type_formula, **on),
        Step("v_formula_off",
             ("關掉公式", "再按一次（現在顯示 <b>{disable_eq}</b>）：回到原本的軸，打的公式會留著，隨時可以再開。"),
             ("Formulas off", "Press it again (it now reads <b>{disable_eq}</b>): the axis goes back; the formula you typed stays, "
              "ready to switch on again."),
             target=lambda: v().formula_enable_button, done=formula_off, skip=switch_off, **on),
        Step("v_panes",
             ("多分格", "<b>版面</b>選「兩格並排」：同一個量測同時看兩種畫法。"),
             ("Several panes", "Choose <b>two panes side by side</b> in the <b>layout</b>: the same measurement drawn "
              "two ways at once."),
             target=lambda: v().pane_layout_combo, done=two_panes, skip=make_two, **on),
        Step("v_pane_pick",
             ("選一格", "<b>點右邊那一格</b>：外框亮起來的就是<b>作用中的分格</b>，設定面板改的就是這一格。"),
             ("Pick a pane", "<b>Click the right pane</b>: the lit frame is the <b>active pane</b>; the settings panel "
              "changes that pane."),
             target=second_pane, done=lambda: v()._active_pane_id == 2,
             skip=lambda: v()._activate_pane(2), **on),
        Step("v_pane_transform",
             ("兩格不同的畫法", "這一格的<b>轉換</b>換成跟另一格不同（例如一格幅度、一格相位）：同一個頻率並排對照。"),
             ("Two ways side by side", "Give this pane another <b>transform</b> than the other (magnitude in one, "
              "phase in the other): the same frequency side by side."),
             target=lambda: v().transform_combo, done=panes_differ, skip=change_pane_transform, **on),
        Step("v_output",
             ("把圖帶走", "點一下圖再按 <b>⌘C / Ctrl+C</b>：圖複製好，直接貼進簡報。<br>"
              "<b>⌘S</b> 存圖、<b>⌘E</b> 匯出數據（檔案選單裡也有）。"),
             ("Take the plot with you", "Click the plot and press <b>⌘C / Ctrl+C</b>: the plot is copied, ready to "
              "paste into slides.<br><b>⌘S</b> saves the picture, <b>⌘E</b> exports the data (also in the File "
              "menu)."),
             target=lambda: v().mode_stack, button="next", **on),
        Step("v_preset",
             ("視圖預設", "按 <b>{save}</b>，取個名字：現在的軸範圍、轉換、版面都存起來，下次一鍵套用。"),
             ("View presets", "Press <b>{save}</b> and name it: the axis ranges, transform and layout are kept, one "
              "click to bring them back."),
             target=preset_target, done=lambda: presets() > state.get("presets", 0), skip=save_preset, **on),
        Step("viewer_done",
             ("Viewer 完成！", "你已經會放大、讀值、剖面、2D 轉 1D、多條 trace、換算與相位延遲、公式、多分格、"
              "輸出與視圖預設。"),
             ("Viewer done!", "You can now zoom, read values, cut, go from 2D to 1D, show several traces, transform, "
              "take off the phase delay, use formulas and panes, take the plot out and keep view presets."),
             button="part_done"),
    ]
