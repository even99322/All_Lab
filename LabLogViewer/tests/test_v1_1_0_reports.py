"""v1.1.0 fitting reports: report language, common name, footer, General summary report, movable panel.

Synthetic data only (no measurement files).
"""

from __future__ import annotations

import csv
import os
from types import SimpleNamespace

import numpy as np
import pytest
from pypdf import PdfReader

from app.analysis.yig_fitting.cpaep import validate as V
from app.analysis.yig_fitting.cpaep.config import CPAEPConfig
from app.analysis.yig_fitting.cpaep.pipeline import run_analysis
from app.analysis.yig_fitting.cpaep.preprocess import Dataset
from app.analysis.yig_fitting.report_lang import BiDict, T, language, report_language


@pytest.fixture(scope="module")
def ep_runs():
    """The same synthetic EP map analysed once in Chinese and once in English."""
    f, current, s = V.synthetic_map("LR")
    ds = Dataset(f * 1e6, s, True, current, "I", "mA", "S21", "synthetic")
    cfg = CPAEPConfig(bootstrap=0, multistart=4, map_bootstrap=0, profile_n_grid=(2.0, 6.0, 0.2))
    runs = {}
    for code in ("zh", "en"):
        with report_language(code):
            runs[code] = run_analysis(ds, cfg, normalisation="already", sections=("quartic",))
    return runs


def test_language_switch_and_tables():
    table = BiDict({"a": ("甲", "A")})
    assert language() == "zh" and T("中", "en") == "中" and table["a"] == "甲"
    with report_language("en_US"):
        assert language() == "en" and T("中", "en") == "en" and table["a"] == "A" and table.get("a") == "A"
    assert language() == "zh"


def test_ep_report_in_english_with_common_name(tmp_path, ep_runs):
    from app.analysis.yig_fitting.cpaep.report import export

    with report_language("en"):
        out = export(ep_runs["en"], tmp_path / "SampleA", prefix="SampleA")
    names = {item.name for item in out.iterdir()}
    assert names == {"SampleA_EP_fit_report.pdf", "images", "pdf", "csv"}
    assert all(item.name.startswith("SampleA_") for item in (out / "csv").iterdir())
    assert all(item.name.startswith("SampleA_") for item in (out / "images").iterdir())
    pdf = PdfReader(out / "SampleA_EP_fit_report.pdf")
    text = "".join(page.extract_text() for page in pdf.pages)
    assert "EP fit report" in text and "How the fits mean" not in text
    assert "What the fits mean and how to read them" in text and "擬合" not in text
    for page in pdf.pages:                                    # the same footer on every page
        assert "LabLogViewer fitting tool" in page.extract_text()
    with open(out / "csv" / "SampleA_table_checks.csv", encoding="utf-8-sig") as stream:
        rows = list(csv.reader(stream))
    assert any("95% interval of n" in row[1] for row in rows[1:])


def test_ep_report_in_chinese_keeps_its_names_and_new_footer(tmp_path, ep_runs):
    from app.analysis.yig_fitting.cpaep.report import PDF_NAME, export

    out = export(ep_runs["zh"], tmp_path / "out")
    assert {item.name for item in out.iterdir()} == {PDF_NAME, "圖檔", "pdf", "csv"}
    pdf = PdfReader(out / PDF_NAME)
    assert "EP 擬合總報告" in pdf.pages[0].extract_text()
    assert all("LabLogViewer 擬合工具" in page.extract_text() for page in pdf.pages)


# -------------------------------------------------------------------------- General summary report
class _FakeController:
    """What the summary report reads from the fitting controller (one single fit, one continuous fit)."""

    def __init__(self, tmp_path):
        import matplotlib

        matplotlib.use("Agg", force=False)
        self.data = {"path": str(tmp_path / "synthetic_resonance.hdf5")}
        rows = [dict(name="f0", unit="GHz", p0="5.0", lo="4.9", hi="5.1", fixed=False),
                dict(name="kappa", unit="MHz", p0="2", lo="0", hi="20", fixed=False),
                dict(name="phi", unit="rad", p0="0", lo="-3.2", hi="3.2", fixed=True)]
        self.w = SimpleNamespace(table=SimpleNamespace(rows=lambda: rows),
                                 cmb_s=SimpleNamespace(currentText=lambda: "S21"),
                                 cmb_func=SimpleNamespace(currentText=lambda: "lorentz"))
        self.fit_ctx = {"names": ["f0", "kappa", "phi"], "units": ["GHz", "MHz", "rad"],
                        "meta": dict(func="lorentz", model_id="lorentz", model_version="1", file="synthetic.hdf5",
                                     file_path=self.data["path"], formula_path="", s_name="S21", idx=3, axis="I",
                                     axis_val=1.5, npts=401, nclean=2, f1=4.95e9, f2=5.05e9, f1b=None, f2b=None)}
        self.fit_result = {"params": np.array([5.0012, 2.31, 0.0]), "errors": np.array([2e-5, 0.04, np.nan]),
                           "mode": "complex_direct", "chi2_red": 1.08, "nfev": 57, "elapsed": 0.21,
                           "r2": 0.9987, "r2_complex": 0.9979}
        records = [dict(idx=i, axis_val=0.5 * i, f1=4.95e9, f2=5.05e9, npts=401, ok=True, r2=0.998, r2_complex=0.997,
                        chi2_red=1.1, nfev=40, msg="", params=[5.0 + 0.001 * i, 2.3, 0.0], errors=[1e-5, 0.05, np.nan])
                   for i in range(5)]
        self.batch = SimpleNamespace(meta={"func": "lorentz", "names": ["f0", "kappa", "phi"], "axis": "I",
                                           "init_mode": "prev"},
                                     records=records, write_export=self._write_batch)
        self.phase = SimpleNamespace(gres=None)

    @staticmethod
    def fit_options():
        return dict(weight=True, eps=0.05, method="trf", loss="linear", maxfev=300000, tol=1e-12)

    @staticmethod
    def _plot(path):
        from matplotlib.figure import Figure

        fig = Figure(figsize=(4, 2.5))
        ax = fig.add_subplot()
        x = np.linspace(4.95, 5.05, 200)
        ax.plot(x, -20 / (1 + ((x - 5.0) / 0.002) ** 2))
        fig.savefig(path, dpi=80)

    def write_single_result(self, path):
        with open(path, "w", encoding="utf-8") as stream:
            stream.write("parameter,value\nf0,5.0012\n")
        self._plot(os.path.splitext(path)[0] + ".png")

    def _write_batch(self, path):
        with open(path, "w", encoding="utf-8") as stream:
            stream.write("idx,f0\n0,5.0\n")
        self._plot(os.path.splitext(path)[0] + "_param.png")


@pytest.mark.parametrize("code, title, footer, image_dir", [
    ("zh", "General 擬合總報告", "LabLogViewer 擬合工具", "圖檔"),
    ("en", "General fit report", "LabLogViewer fitting tool", "images"),
])
def test_general_summary_report(tmp_path, code, title, footer, image_dir):
    from app.analysis.yig_fitting.general_report import PDF_NAMES, export_general_report

    controller = _FakeController(tmp_path)
    folder = export_general_report(controller, tmp_path / "results", code, "Run 7")
    assert folder.name == "Run 7"
    report = folder / f"Run 7_{PDF_NAMES[code]}"
    assert report.is_file()
    assert sorted(item.name for item in (folder / "csv").iterdir()) == [
        "Run 7_synthetic_resonance_lorentz_batch.csv", "Run 7_synthetic_resonance_lorentz_slice3.csv"]
    assert all(item.name.startswith("Run 7_") for item in (folder / image_dir).iterdir())
    pdf = PdfReader(report)
    text = "".join(page.extract_text() for page in pdf.pages)
    assert title in text and ("curve_fit" in text) and "5.0012" in text
    assert all(footer in page.extract_text() for page in pdf.pages)
    again = export_general_report(controller, tmp_path / "results", code, "Run 7")
    assert again.name == "Run 7_2"                       # never overwrites an earlier export


def test_general_report_without_results_says_so(tmp_path):
    from app.analysis.yig_fitting.general_report import export_general_report

    controller = _FakeController(tmp_path)
    controller.fit_result = None
    controller.batch.records = []
    with pytest.raises(ValueError):
        export_general_report(controller, tmp_path, "en", "")


# -------------------------------------------------------------------------- fitting window parts
@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def test_unpinned_settings_panel_moves_and_resizes(qapp):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    from app.analysis.yig_fitting.ui.main_window import MainWindow

    window = MainWindow()
    window.resize(1400, 900)
    window.show()
    qapp.processEvents()
    panel = window.settings_panel
    window.btn_settings_pin.setChecked(False)
    qapp.processEvents()
    start = panel.geometry()
    QTest.mousePress(panel, Qt.MouseButton.LeftButton, pos=QPoint(60, 10))
    QTest.mouseMove(panel, QPoint(160, 70))
    QTest.mouseRelease(panel, Qt.MouseButton.LeftButton, pos=QPoint(160, 70))
    moved = panel.geometry()
    assert (moved.x() - start.x(), moved.y() - start.y()) == (100, 60)
    edge = panel.rect()
    QTest.mousePress(panel, Qt.MouseButton.LeftButton, pos=QPoint(edge.width() - 3, edge.height() // 2))
    QTest.mouseMove(panel, QPoint(edge.width() + 57, edge.height() // 2))
    QTest.mouseRelease(panel, Qt.MouseButton.LeftButton, pos=QPoint(edge.width() + 57, edge.height() // 2))
    assert panel.width() == moved.width() + 60
    window.btn_settings_pin.setChecked(True)                     # pinned: back beside the plots
    qapp.processEvents()
    assert panel.geometry().y() == 0
    window.btn_settings_pin.setChecked(False)                    # unpinned again: where it was left
    qapp.processEvents()
    assert panel.geometry().topLeft() == moved.topLeft()
    window.close()


def test_output_settings_have_name_language_and_report_buttons(qapp):
    from app.analysis.yig_fitting.ui.main_window import MainWindow

    window = MainWindow()
    assert window.report_language() in ("zh", "en")
    window.txt_out_name.setText('a/b:"c"')
    assert window.output_common_name() == "a_b__c_"
    assert len(window.report_buttons) == 4
    window.close()


def test_pdf_reports_draw_plots_on_white(qapp, tmp_path):
    from app.settings.store import SettingsStore
    from app.theme import WHITE_PLOT, ThemeManager

    manager = ThemeManager(qapp, SettingsStore(tmp_path / "theme.json"), qapp)
    manager.set_mode("dark")
    manager.set_export_plot_background("theme")                  # the user exports in the theme's colours
    assert manager.export_plot_colors.background != WHITE_PLOT.background
    with manager.white_export():                                 # ... but a PDF report is always white
        assert manager.export_plot_colors == WHITE_PLOT
    assert manager.export_plot_colors.background != WHITE_PLOT.background


def test_export_window_previews_and_remembers(qapp, tmp_path, monkeypatch):
    from app.analysis.yig_fitting.general_report import PDF_NAMES
    from app.analysis.yig_fitting.cpaep.report import prefixed
    from app.analysis.yig_fitting.ui import export_dialog
    from app.analysis.yig_fitting.ui.export_dialog import ExportDialog

    monkeypatch.setenv("LABLOGVIEWER_PREFS_FILE", str(tmp_path / "prefs.ini"))
    preview = lambda folder, name, language: os.path.join(os.path.join(folder, name) if name else folder,  # noqa: E731
                                                          prefixed(PDF_NAMES[language], name))
    dialog = ExportDialog(None, report=True, default_folder=str(tmp_path), preview=preview)
    dialog.name.setText("Run 9")
    dialog.language.setCurrentIndex(dialog.language.findData("en"))
    assert dialog.preview_label.text().endswith(os.path.join("Run 9", "Run 9_General_fit_report.pdf"))
    dialog.accept()
    assert export_dialog.remembered() == {"folder": str(tmp_path), "name": "Run 9", "language": "en"}
    csv_only = ExportDialog(None, report=False, default_folder=str(tmp_path))
    assert csv_only.name.text() == "Run 9" and csv_only.language.isHidden()   # offered again; no language for CSV


def test_unique_path_never_overwrites(tmp_path):
    from app.analysis.yig_fitting.controller import unique_path

    first = tmp_path / "a.csv"
    assert unique_path(str(first)) == str(first)
    first.write_text("x")
    (tmp_path / "a_2.csv").write_text("x")
    assert unique_path(str(first)) == str(tmp_path / "a_3.csv")


def _cjk(text):
    import re

    return re.findall(r"[一-鿿]+", text)


def test_chinese_result_exported_in_english_by_translation(tmp_path, ep_runs):
    """Analysed in Chinese, written in English: translated sentence by sentence, nothing re-run."""
    from app.analysis.yig_fitting.cpaep.report import export
    from app.analysis.yig_fitting.report_lang import results_made_in

    bundle = ep_runs["zh"]
    assert _cjk(bundle.quartic.conclusion)                         # the result itself is Chinese
    with report_language("en"), results_made_in("zh"):
        out = export(bundle, tmp_path / "en")
    pdf = PdfReader(out / "EP_fit_report.pdf")
    text = "".join(page.extract_text() for page in pdf.pages)
    assert _cjk(text) == []                                        # no Chinese left anywhere in the PDF
    assert "The data support quartic behaviour" in text or "The data cannot tell" in text
    for name in ("table_checks.csv", "table_quartic.csv"):
        with open(out / "csv" / name, encoding="utf-8-sig") as stream:
            assert _cjk(stream.read()) == [], name
    assert bundle.quartic.conclusion == ep_runs["zh"].quartic.conclusion   # the result is not changed


def test_english_result_exported_in_chinese_by_translation(tmp_path, ep_runs):
    from app.analysis.yig_fitting.cpaep.report import PDF_NAME, export
    from app.analysis.yig_fitting.report_lang import results_made_in

    bundle = ep_runs["en"]
    with report_language("zh"), results_made_in("en"):
        out = export(bundle, tmp_path / "zh")
    text = "".join(page.extract_text() for page in PdfReader(out / PDF_NAME).pages)
    zh_text = "".join(page.extract_text() for page in PdfReader(export(ep_runs["zh"], tmp_path / "zh2") / PDF_NAME).pages)
    assert "資料支持四次方行為" in text or "資料不足以區分" in text
    assert ("The data support" not in text) and ("Why:" not in text)
    # the same conclusions as the run made in Chinese
    assert ep_runs["zh"].quartic.conclusion.split("：")[0] in text and len(_cjk(text)) >= len(_cjk(zh_text)) * 0.9


@pytest.mark.parametrize("code, heading, question", [
    ("zh", "常見問題", "log-log 圖和 n 的區間是同一套算法嗎？"),
    ("en", "Frequently asked questions", "Is the log-log plot the same method as the interval of n?"),
])
def test_ep_report_answers_the_usual_questions(tmp_path, ep_runs, code, heading, question):
    from app.analysis.yig_fitting.cpaep.report import PDF_NAMES, export, report_markdown

    with report_language(code):
        out = export(ep_runs[code], tmp_path / code)
        markdown = report_markdown(ep_runs[code])
    text = "".join(page.extract_text() for page in PdfReader(out / PDF_NAMES[code]).pages)
    flat = text.replace("\n", "")
    assert heading in flat and question.replace(" ", "")[:12] in flat.replace(" ", "")
    assert "3.84" in flat                                             # the thresholds actually used are quoted
    assert heading in markdown and question in markdown


def test_general_report_answers_the_usual_questions(tmp_path):
    from app.analysis.yig_fitting.general_report import PDF_NAMES, export_general_report

    for code, heading in (("zh", "常見問題"), ("en", "Frequently asked questions")):
        folder = export_general_report(_FakeController(tmp_path), tmp_path / code, code, "")
        report = next(folder.glob(f"*{PDF_NAMES[code]}"))
        text = "".join(page.extract_text() for page in PdfReader(report).pages).replace("\n", "")
        assert heading in text and "R²" in text


def test_general_report_adds_continuous_questions_when_there_is_a_continuous_fit(tmp_path):
    from app.analysis.yig_fitting.general_report import PDF_NAMES, export_general_report

    folder = export_general_report(_FakeController(tmp_path), tmp_path / "zh", "zh", "")
    text = "".join(p.extract_text() for p in PdfReader(next(folder.glob(f"*{PDF_NAMES['zh']}"))).pages)
    assert "參數曲線突然跳一下" in text.replace("\n", "")         # the fake controller has a continuous fit


@pytest.mark.parametrize("kind", ["calib", "bic", "gse", "gap", "combo"])
def test_every_topic_analysis_has_its_questions_in_both_languages(kind):
    from app.analysis.yig_fitting.faq import topic_faq
    from app.localization.zh_source import has_chinese

    with report_language("zh"):
        zh = topic_faq(kind)
    with report_language("en"):
        en = topic_faq(kind)
    assert len(zh) == len(en) >= 3
    assert all(has_chinese(q + a) for q, a in zh)
    assert not any(has_chinese(q + a) for q, a in en)


def test_topic_csv_export_ends_with_the_questions(tmp_path):
    import csv

    from app.analysis.topic.ui import _Panel
    from app.localization.zh_source import has_chinese

    panel = SimpleNamespace(kind="bic")
    path = tmp_path / "bic.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        _Panel._write_faq(panel, csv.writer(handle))
    text = path.read_text(encoding="utf-8-sig")
    assert text.count("# ") > 10 and ("BIC" in text) and ("κ_ext" in text)
    assert has_chinese(text) or "Frequently asked questions" in text      # in the program language


def test_scaling_csv_can_end_with_the_questions(tmp_path):
    from app.analysis.yig_fitting.core.ep_scaling import Settings, analyze, prepare_trace
    from app.analysis.yig_fitting.core.ep_scaling_report import write_csv

    freq = np.linspace(4.99e9, 5.01e9, 301)
    power = 1e-4 + 2e-3 * ((freq - 5e9) / 1e6) ** 4
    trace = prepare_trace(freq, power, y_is_power=True)
    result = analyze(trace, Settings((freq.min(), freq.max())))
    with report_language("en"):
        write_csv(tmp_path / "a.csv", trace, result, "Synthetic", faq=True)
    write_csv(tmp_path / "b.csv", trace, result, "Synthetic")
    assert "When is it \"\"consistent with quartic scaling\"\"?" in (tmp_path / "a.csv").read_text(encoding="utf-8-sig")
    assert "Frequently asked questions" not in (tmp_path / "b.csv").read_text(encoding="utf-8-sig")


def test_phase_questions_in_summary_with_a_phase_line_and_in_global_text(tmp_path):
    from app.analysis.yig_fitting.general_report import PDF_NAMES, export_general_report
    from app.analysis.yig_fitting.phase_controller import phase_faq_text

    controller = _FakeController(tmp_path)
    controller.phase = SimpleNamespace(gres=None, line_info={"T": 1.0})      # a phase line, no global fit
    folder = export_general_report(controller, tmp_path / "en", "en", "")
    text = "".join(p.extract_text() for p in PdfReader(next(folder.glob(f"*{PDF_NAMES['en']}"))).pages)
    assert "phase line T" in text.replace("\n", " ")
    assert "T > 0" in phase_faq_text() or "T 的正負" in phase_faq_text()
