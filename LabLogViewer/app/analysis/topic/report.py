"""Topic Analysis PDF report (v1.1.0): one analysis, white pages, Chinese or English, with its questions.

What the panel shows goes in: where the data came from and how it was calibrated, the verdict and summary, every
plot tab (redrawn on white), the result table, and the frequently asked questions of that analysis. The panel's
texts are written in Chinese; an English report translates them sentence by sentence (no new analysis).
"""

from __future__ import annotations

import time
from pathlib import Path
from tempfile import TemporaryDirectory

from app.analysis.yig_fitting.report_lang import T, language, report_language

NAMES = {"calib": lambda: T("資料與校正", "Data & calibration"), "bic": lambda: T("暗態／BIC", "Dark state / BIC"),
         "gse": lambda: "Giant Spin Ensemble", "gap": lambda: "Band Gap",
         "combo": lambda: T("組合分析", "Combined analysis")}
MAX_ROWS = 60             # longer result tables are sampled in the PDF (the CSV has them all)
FILE_STEMS = {"calib": "Calibration", "bic": "BIC", "gse": "GSE", "gap": "BandGap", "combo": "Combined"}


def analysis_name(kind: str) -> str:
    return NAMES.get(kind or "calib", NAMES["calib"])()


def file_name(kind: str) -> str:
    """``專題分析報告_BIC.pdf`` / ``Topic_report_BIC.pdf`` in the current report language."""
    return T("專題分析報告_", "Topic_report_") + FILE_STEMS.get(kind or "calib", "Calibration") + ".pdf"


def say(text: str) -> str:
    """A text the Topic panels wrote (in Chinese), in the report language; English is translated line by line."""
    text = str(text)
    if language() != "en":
        return text
    from app.localization.zh_source import zh_to_en

    return "\n".join(zh_to_en(line) if line.strip() else line for line in text.split("\n"))


def original(widget) -> str:
    """The text a label was given by the program (the English interface shows a translation of it)."""
    from app.localization.zh_source import zh_to_en

    shown = widget.text()
    source = widget.property("_lv_source_text")
    return str(source) if source not in (None, "") and zh_to_en(str(source)) == shown else shown


def _tab_title(center, index) -> str:
    sources = getattr(center, "_lv_tab_sources", None)
    return str(sources[index]) if sources and index < len(sources) else center.tabText(index)


def _canvases(panel):
    """(tab title, figure) of every plot tab, drawn even when the tab was never opened."""
    from .ui import Canvas

    found = []
    center = panel.center
    for index in range(center.count()):
        widget = center.widget(index)
        for canvas in ([widget] if isinstance(widget, Canvas) else []) + widget.findChildren(Canvas):
            if canvas._pending is not None:               # a tab never shown: draw it now
                draw, canvas._pending = canvas._pending, None
                draw()
                canvas.apply_scientific_plot_appearance(canvas._plot_colors, draw=False)   # as if it were shown
            if any(ax.axison and ax.has_data() for ax in canvas.fig.axes):     # not a "fill in N first" note
                found.append((_tab_title(center, index), canvas.fig))
    return found


def write_report(panel, path, language: str = "zh") -> Path:
    """Write the PDF for ``panel`` (a Topic panel with a result) to ``path``; returns the path."""
    from reportlab.platypus import Image, KeepTogether, Paragraph

    from app import __version__
    from app.analysis.yig_fitting.cpaep.pdf_report import _Pages, _text, faq_pages
    from app.analysis.yig_fitting.cpaep.report import white_figures
    from app.analysis.yig_fitting.faq import topic_faq

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    kind = getattr(panel, "kind", "") or "calib"
    with report_language(language), TemporaryDirectory(prefix=".topic-report-") as staging:
        staging = Path(staging)
        title = T("專題分析報告", "Topic analysis report") + " — " + analysis_name(kind)
        pages = _Pages(path, staging, {}, title=title)
        pages.paragraph(title, "title")
        source = str(getattr(panel.ctx.experiment, "source_path", "") or "—")
        pages.paragraph(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  ·  LabLogViewer {__version__}", "small")
        pages.table((T("項目", "Item"), T("內容", "Value")),
                    [(T("紀錄", "Record"), say(line)) for line in panel.ctx.provenance()] or [(T("資料", "Data"), source)],
                    (1, 4))
        pages.paragraph(T("結果", "Result"), "section")
        if original(panel.verdict).strip():
            pages.paragraph(say(original(panel.verdict)), "sub")
        for line in original(panel.summary).splitlines():
            if line.strip():
                pages.paragraph(say(line))
        plots = _canvases(panel)
        with white_figures([figure for _, figure in plots]):
            for number, (name, figure) in enumerate(plots, 1):
                picture = staging / f"plot_{number}.png"
                _save(figure, picture)
                image = Image(str(picture))
                scale = min(pages.width / image.imageWidth, 330 / image.imageHeight)
                image.drawWidth, image.drawHeight = image.imageWidth * scale, image.imageHeight * scale
                items = [image, Paragraph(_text(say(name)), pages.styles["small"])]
                if number == 1:                                   # the heading stays with the first plot
                    items.insert(0, Paragraph(_text(T("圖", "Plots")), pages.styles["section"]))
                pages.story.append(KeepTogether(items))
        headers, rows = panel.export_rows()
        if rows:
            pages.page(wide=len(headers) > 6)
            pages.paragraph(T("結果表", "Result table"), "section")
            pages.paragraph(T("數值四捨五入到 6 位有效數字；原始精度請用「匯出 CSV…」。",
                              "Values are rounded to 6 significant figures; use Export CSV… for full precision."),
                            "small")
            if len(rows) > MAX_ROWS:                              # e.g. one row per frequency point
                step = -(-len(rows) // MAX_ROWS)
                pages.paragraph(T(f"表格共 {len(rows)} 列，這裡每 {step} 列列出一列；完整資料請用「匯出 CSV…」。",
                                  f"The table has {len(rows)} rows; every {step}th row is listed here. Use Export "
                                  "CSV… for all of them."), "small")
                rows = rows[::step]
            pages.table([say(h) for h in headers], [[_value(v) for v in row] for row in rows])
        faq_pages(pages, topic_faq(kind), T("看報告時最常被問到的問題；括號中的數值是預設門檻，這次使用的設定見上方結果與紀錄。",
                                            "The questions most often asked about these results; numbers in brackets "
                                            "are the default thresholds, the settings used this time are in the "
                                            "result and record above."))
        pages.doc.build(pages.story)
    return path


def _save(figure, picture: Path) -> None:
    """Save at the size of a plot tab, its words in the report language; the figure is left as it was."""
    from matplotlib.text import Text

    size = tuple(figure.get_size_inches())
    texts = []
    if language() == "en":
        from app.localization.zh_source import has_chinese, zh_to_en

        for item in figure.findobj(Text):
            if has_chinese(item.get_text()):
                texts.append((item, item.get_text()))
                item.set_text(zh_to_en(item.get_text()))
    try:
        figure.set_size_inches(8, 4.6)
        figure.savefig(picture, dpi=160, facecolor="white")
    finally:
        figure.set_size_inches(*size)
        for item, text in texts:
            item.set_text(text)
        canvas = getattr(figure, "canvas", None)
        if canvas is not None and hasattr(canvas, "draw_idle"):
            canvas.draw_idle()


def _value(value):
    import numpy as np

    if isinstance(value, (float, np.floating)):
        return "—" if not np.isfinite(value) else f"{value:.6g}"
    return say(str(value))
