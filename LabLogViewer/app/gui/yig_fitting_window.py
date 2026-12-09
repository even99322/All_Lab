"""Reference-derived fitting workspace bound to one source Viewer Data."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QStackedWidget

from app.analysis.yig_fitting.controller import FitController
from app.analysis.yig_fitting.core.paths import session_path
from app.analysis.yig_fitting.core.settings import SessionStore
from app.analysis.yig_fitting.ui.cpaep_panel import CPAEPPanel
from app.analysis.yig_fitting.ui.ep_scaling import EPScalingPanel
from app.analysis.yig_fitting.ui.main_window import MainWindow as FittingMainWindow


class YigMirrorFittingWindow(FittingMainWindow):
    def __init__(self, experiment, source_viewer):
        super().__init__(source_viewer)
        self.setWindowFlag(Qt.Window, True)
        self.source_identity = experiment.data_identity
        self.source_path = str(experiment.source_path)
        self.source_log_name = str(experiment.display_name)
        self.source_experiment = experiment
        self.setWindowTitle(f"YIG Mirror Analysis - {self.source_log_name}")
        self._use_analysis_icon()
        self._install_annotation(source_viewer)

        store = SessionStore(session_path(self.source_identity))
        self.fit_controller = FitController(self, store=store, source_path=self.source_path)
        self.cpaep = CPAEPPanel(experiment, lambda: self._viewer_ep_selection(source_viewer), self)
        transform_store = getattr(source_viewer, "transform_store", None)
        self.ep_scaling = EPScalingPanel(
            experiment, lambda: self._viewer_scaling_trace(source_viewer), self,
            transforms=transform_store.list_all() if transform_store else None,
            attach_report=self.cpaep.attach_scaling,
            reference=lambda: self.cpaep.bundle,
        )
        self.ep_workspace = QStackedWidget()
        self.ep_workspace.addWidget(self.cpaep)
        self.ep_workspace.addWidget(self.ep_scaling)
        self.tabs.addTab(self.ep_workspace, "EP")
        self._add_topic_steps(experiment)
        self.cpaep.refine_viewer_requested.connect(self._open_ep_refinement)
        self.cpaep.refine_trace_requested.connect(self._open_ep_refinement)
        self.ep_scaling.back_requested.connect(lambda: self.ep_workspace.setCurrentWidget(self.cpaep))
        self.ep_workspace.currentChanged.connect(self._analysis_tab_changed)
        self.tabs.currentChanged.connect(self._analysis_tab_changed)
        self.operation_journal = getattr(source_viewer, "operation_journal", None)
        for button, label in (
            (self.btn_fit, "Single Trace Fit started"),
            (self.btn_batch, "Continuous Fit started"),
            (self.phase_panel.btn_link_batch, "Phase-linked Continuous Fit started"),
            (self.phase_panel.btn_global, "Global Linked Fit started"),
            (self.phase_panel.btn_coarse_run, "Coarse Node/Antinode processing started"),
            (self.phase_panel.btn_estimate, "Phase and physical-position estimation started"),
            (self.phase_panel.btn_detect, "Dip candidate extraction started"),
            (self.phase_panel.btn_from_nodes, "Phase estimation from candidates started"),
        ):
            button.clicked.connect(
                lambda _checked=False, operation=label: self._journal_operation(operation)
            )
        real_only = self.cpaep.channels and not any(trace.complex for trace in self.cpaep.channels.values())
        if real_only:
            self.data_worker = None
            self.show_step("ep")
        else:
            self.data_worker = self.fit_controller.load_experiment(experiment)

    def _use_analysis_icon(self):
        """The Fitting window shares the 3D window's icon (Settings > Appearance), not the app icon."""
        from app.gui.app_icon import current_three_d_icon
        from app.theme import get_theme_manager

        manager = get_theme_manager()
        icon = current_three_d_icon(manager.store if manager is not None else None)
        if not icon.isNull():
            self.setWindowIcon(icon)

    @staticmethod
    def _viewer_trace(viewer):
        if not hasattr(viewer, "_export_mode_for_pane"):
            return None, 0
        pane = viewer._active_pane_id
        mode = viewer._export_mode_for_pane(pane)
        channel = viewer._export_channel_name(pane, mode)
        entry = viewer.log_entries.current_row()
        if mode == 0:
            try:
                x, y, _, entry = viewer._export_1d_context(pane)
                channel = (x if y.source == "point_index" and x.domain == "points" else y).base_channel
            except ValueError:
                pass
        return channel, entry

    def _remote_trace(self, viewer):
        """In the separate analysis process the Viewer lives in the main process: ask it."""
        remote = getattr(viewer, "remote_trace", None)
        if not callable(remote):
            return None
        snap = remote()
        if snap.get("identity") != self.source_identity:
            raise ValueError("請在 Viewer 開啟與此 EP 分頁相同的量測檔，再帶入 Trace。")
        return snap

    def _viewer_ep_selection(self, viewer):
        snap = self._remote_trace(viewer)
        if snap is not None:
            return snap["channel"], tuple(snap["selection"]) or (int(snap["entry"]),)
        experiment = getattr(viewer, "experiment", None)
        if experiment is None or experiment.data_identity != self.source_identity:
            raise ValueError("請在 Viewer 開啟與此 EP 分頁相同的量測檔，再帶入 Trace。")
        channel, entry = self._viewer_trace(viewer)
        selected = viewer.trace_selection.ordered_selection()
        return channel, selected or (int(entry),)

    def _viewer_scaling_trace(self, viewer):
        snap = self._remote_trace(viewer)
        if snap is not None:
            return snap["channel"], int(snap["entry"])
        experiment = getattr(viewer, "experiment", None)
        if experiment is not None and experiment.data_identity != self.source_identity:
            raise ValueError("請在 Viewer 開啟與此 EP 分頁相同的量測檔，再帶入 Trace。")
        return self._viewer_trace(viewer)

    def _open_ep_refinement(self, bundle=None):
        if bundle is None:
            if not self.ep_scaling.use_viewer_trace():
                self.cpaep.status.setText(self.ep_scaling.status.text())
                return
        else:
            self.ep_scaling.use_quartic_trace(bundle)
        self.ep_workspace.setCurrentWidget(self.ep_scaling)

    def _add_topic_steps(self, experiment):
        """Topic Analysis: EP (existing panels) and the BIC, GSE and Band Gap analyses with their shared calibration."""
        from app.analysis.topic.ui import TopicPanels

        self.topic = TopicPanels(experiment, self)
        self.add_step("calib", "topic", "0", "Data and Calibration", views=[("Data and Calibration", self.topic.calib.center)],
                      side=self.topic.calib.side, bar=self.topic.calib.bar)
        self.add_step("ep", "topic", "E", "EP", views=[("EP", self.ep_workspace)])
        for key, number, label, panel in (("bic", "B", "BIC / Dark State", self.topic.bic),
                                          ("gse", "G", "Giant Spin Ensemble", self.topic.gse),
                                          ("gap", "◫", "Band Gap", self.topic.gap),
                                          ("combo", "＋", "Combined Analysis", self.topic.combo)):
            self.add_step(key, "topic", number, label, views=[(label, panel.center)], side=panel.side, bar=panel.bar)

    def _analysis_tab_changed(self, _index):
        """EP panels only redraw while visible (the step layout itself is handled by the main window)."""
        in_ep = self.tabs.currentWidget() is self.ep_workspace
        panel = self.ep_workspace.currentWidget() if in_ep else None
        self.cpaep.set_active(panel is self.cpaep)
        self.ep_scaling.set_active(panel is self.ep_scaling)

    def _journal_operation(self, label: str) -> None:
        if callable(self.operation_journal):
            self.operation_journal(label, data=self.source_log_name)

    def _install_annotation(self, source_viewer) -> None:
        """Pen / laser overlay on the analysis plots (display only, never saved)."""
        from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget
        from app.gui.annotation import AnnotationSession, lock_widgets, make_annotation_button

        # The pen sits in the top bar, next to Settings & Output.
        self.annotation_button = make_annotation_button(24)
        self.annotation_button.setObjectName("annotationToggleLarge")
        self.annotation_button.setFixedSize(36, 36)
        self.tabs.tabBar().setObjectName("yigAnalysisTabs")
        self.top_tools.addWidget(self.annotation_button)
        layout_buttons = [
            button for button in self.findChildren(QPushButton)
            if button.text().replace("&", "") in {"Grid View", "Focus Pane", "Reset Layout"}
        ]
        self.annotation = AnnotationSession(
            self, self.annotation_button, regions=lambda: [([self.tabs], False)],
            lock=lock_widgets([self.tabs.tabBar(), self.nav, self.view_bar, *layout_buttons], [self.tabs]),
            localizer=getattr(source_viewer, "localizer", None),
        )

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        self.cpaep.cancel()
        self.topic.cancel_all()
        self.cpaep.set_active(False)
        self.ep_scaling.set_active(False)
        annotation = getattr(self, "annotation", None)
        if annotation is not None:
            annotation.set_active(False)
        super().closeEvent(event)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        super().showEvent(event)
        self._analysis_tab_changed(self.tabs.currentIndex())
