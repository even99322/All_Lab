"""Paginated, searchable EP report with the tables and plot data attached."""

from __future__ import annotations

import csv
import math
import os
import re
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.sax.saxutils import escape

from matplotlib import get_data_path
from pypdf import PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont, TTFError
from reportlab.platypus import (
    BaseDocTemplate, CondPageBreak, Frame, Image, KeepTogether, LongTable,
    NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, TableStyle,
)

from ..core.ep_scaling import MODELS as SCALING_MODELS
from .config import LABELS
from .fit_quartic import _ci_text
from .plot_data import write_data_archive
from .preprocess import NORMALISATIONS
from ..report_lang import BiDict, T, footer_text
from ..report_lang import tr
from ..faq import ep_faq


INK = colors.HexColor("#172e3b")
MUTED = colors.HexColor("#475d68")
ACCENT = colors.HexColor("#215e72")
RULE = colors.HexColor("#cedde3")
PALE = colors.HexColor("#edf4f6")
VERDICTS = BiDict({"PASS": ("通過", "passed"), "WARN": ("警告", "warning"), "FAIL": ("不通過", "failed"),
                   "INCONCLUSIVE": ("無法判斷", "inconclusive")})
VERDICT_INK = {"PASS": "#215f45", "WARN": "#88511f", "FAIL": "#963734", "INCONCLUSIVE": "#625087"}
SECTIONS = BiDict({"quartic": ("§4 四次方擬合", "§4 Quartic fit"), "map": ("§5 二維整體擬合", "§5 Global 2D fit"),
                   "merging": ("§6 W 形合併", "§6 W-shape merging")})
PLOTS = BiDict({
    "fig_quartic_fit": (("四次方擬合", "Quartic fit"),
                        ("點為量測；線為 n 固定為 2、4 與 n 自由擬合。陰影標出主要擬合窗口。",
                         "Dots are measured; lines are the fits with n fixed to 2, 4 and n free. The shade marks the main window.")),
    "fig_loglog_slope": (("局部斜率", "Local slope"),
                         ("比較扣除底噪後的功率與斜率 2、4 的參考線。", "Power above the floor against reference slopes 2 and 4.")),
    "fig_profile_n": (("指數的信賴區間", "Interval of the exponent"),
                      ("查看各窗口的 χ² profile 及主要窗口的 95% 區間。", "χ² profile of each window and the 95% interval of the main one.")),
    "fig_residuals": (("標準化殘差", "Standardised residuals"),
                      ("比較兩種固定指數模型的殘差分布。", "Residuals of the two fixed-exponent models.")),
    "fig_map_fit": (("量測、模型與殘差", "Measured, model and residual"),
                    ("前兩欄使用相同的幅度色階；第三欄是複數殘差的幅度除以 σ。",
                     "The first two columns share one magnitude scale; the third is the complex residual magnitude over σ.")),
    "fig_complex_plane": (("複平面的零點與極點", "Zeros and poles in the complex plane"),
                          ("圓點為零點，叉號為極點。色階代表失諧量（MHz）。", "Dots are zeros, crosses are poles. Colour is the detuning (MHz).")),
    "fig_sqrt_scaling": (("EP 附近的分裂量", "Splitting near the EP"),
                         ("以斜率 0.5 與 1.0 為參考，比較零點與極點的分裂。", "Zero and pole splitting against slopes 0.5 and 1.0.")),
    "fig_W_merging": (("凹陷追蹤與間距", "Dip tracking and spacing"),
                      ("左圖標出每條掃描的凹陷，右圖顯示觀測間距和擬合曲線。",
                       "Left: the dips of every sweep. Right: the observed spacing and the fitted curve.")),
    "fig_ep_scaling_fit": (("單條擬合與殘差", "Single-trace fit and residual"),
                           ("陰影為擬合範圍，殘差以實測值減去擬合值計算。", "The shade is the fit range; residual = measured − fitted.")),
    "fig_ep_scaling_loglog": (("雙對數斜率", "Log–log slope"),
                              ("分別查看共振中心兩側，扣除擬合底值後的局部斜率。",
                               "Local slope on each side of the centre, after removing the fitted floor.")),
    "fig_ep_scaling_windows": (("窗口穩定性", "Window stability"),
                               ("各窗口的自由指數估計及 95% 信賴區間。", "Free exponent of each window with its 95% interval.")),
    "fig_ep_scaling_taylor": (("複數 Taylor 診斷", "Complex Taylor check"),
                              ("在所選模型的共振中心展開複數振幅，並比較實部與虛部。",
                               "The complex amplitude expanded at the chosen model's centre; real and imaginary parts compared.")),
})
TABLES = BiDict({"table_quartic.csv": ("§4 各窗口與模型的參數", "§4 Parameters per window and model"),
                 "table_models.csv": ("§5 各模型參數與誤差", "§5 Parameters and errors per model"),
                 "table_conditions.csv": ("§5 EP 條件與誤差", "§5 EP conditions and errors"),
                 "table_checks.csv": ("逐項檢定、門檻與判定", "Every check, threshold and verdict")})
ATTACHMENT = "EP_results_and_plot_data.zip"
MARGIN = 43
PORTRAIT_WIDTH = A4[0] - 2 * MARGIN
WIDE_WIDTH = A4[1] - 2 * MARGIN


@lru_cache(maxsize=1)
def _fonts():
    font_dir = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    candidates = (
        (Path("/System/Library/Fonts/Supplemental/Songti.ttc"), 7, 2),
        (font_dir / "msjh.ttc", 0, 0),
        (font_dir / "mingliu.ttc", 0, 0),
        (font_dir / "msyh.ttc", 0, 0),
        (Path("/usr/share/fonts/truetype/arphic/uming.ttc"), 0, 0),
    )
    fallback = Path(get_data_path()) / "fonts/ttf/DejaVuSans.ttf"
    pdfmetrics.registerFont(TTFont("EP Symbols", str(fallback)))
    pdfmetrics.registerFont(TTFont("EP Math", str(fallback.with_name("DejaVuSerif-Italic.ttf"))))
    for path, regular_index, bold_index in candidates:
        if not path.is_file():
            continue
        try:
            body = TTFont("EP Text", str(path), subfontIndex=regular_index)
            heading = TTFont("EP Heading", str(path), subfontIndex=bold_index)
        except (TTFError, OSError):
            continue
        pdfmetrics.registerFont(body)
        pdfmetrics.registerFont(heading)
        return body.fontName, heading.fontName, body.face.charToGlyph
    font = UnicodeCIDFont("MSung-Light")
    pdfmetrics.registerFont(font)
    return font.fontName, font.fontName, None


def _text(value):
    """Render literal report text with math indices and glyph fallback."""
    coverage = _fonts()[2]
    symbols = pdfmetrics.getFont("EP Symbols").face.charToGlyph
    value = tr(str(value))                       # a result analysed in the other language (v1.1.0)
    value = str(value).replace("\u0000", "").replace("\r\n", "\n").replace("\r", "\n")
    if coverage is None:
        encoded = escape(value)
    else:
        encoded = "".join(f'<font name="EP Symbols">{escape(char)}</font>'
                          if ord(char) not in coverage and ord(char) in symbols else escape(char)
                          for char in value)
    encoded = re.sub(r"\^\{([^{}]+)\}|\^([0-9a-zA-Zα]+)", r"<super>\1\2</super>", encoded)
    encoded = re.sub(r"([γκΔΣ])([0-9]{1,2})(?![0-9])", r"\1<sub>\2</sub>", encoded)
    encoded = re.sub(r"(?<!\w)([fzp])([0-9]{1,2})(?!\w)", r"\1<sub>\2</sub>", encoded)
    encoded = re.sub(r"(?<!\w)([σ])([SR])(?!\w)", r"\1<sub>\2</sub>", encoded)
    encoded = re.sub(r"(?<!\w)(χ²|S|R|F|f|I|Γ|σ|δ|s)_([0-9A-Za-z]+)\b", r"\1<sub>\2</sub>", encoded)
    return encoded.replace("\n", "<br/>")


def _number(value):
    return f"{value:.7g}" if math.isfinite(value) else "—"


def _cell(value):
    value = str(value)
    if re.fullmatch(r"[+-]?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?", value):
        return _number(float(value))
    return "—" if value.lower() in ("", "nan", "inf", "-inf") else value


class _Pages:
    def __init__(self, path, image_dir, figures, title=None):
        self.doc = BaseDocTemplate(str(path), title=title or T("EP 擬合總報告", "EP fit report"), author="LabLogViewer",
                                   pageCompression=1, leftMargin=MARGIN, rightMargin=MARGIN)
        body, heading, _ = _fonts()
        self.styles = {}
        for name, font, size, leading, color, below in (
            ("title", heading, 29, 38, INK, 6), ("section", heading, 19, 26, INK, 9),
            ("sub", heading, 12, 17, ACCENT, 4), ("body", body, 10.4, 16, INK, 5),
            ("small", body, 9, 13.5, MUTED, 5), ("math", heading, 13, 20, ACCENT, 8),
            ("cell", body, 9, 13, INK, 0), ("header", heading, 9, 13, INK, 0),
        ):
            self.styles[name] = ParagraphStyle(name, fontName=font, fontSize=size, leading=leading,
                                               textColor=color, spaceAfter=below, wordWrap="CJK",
                                               keepWithNext=name in ("title", "section"))
        for name, size in (("portrait", A4), ("wide", landscape(A4))):
            frame = Frame(MARGIN, 44, size[0] - 2 * MARGIN, size[1] - 87,
                          leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
            self.doc.addPageTemplates(PageTemplate(name, frames=[frame], pagesize=size, onPage=self.footer))
        self.story = []
        self.width = PORTRAIT_WIDTH
        self.image_dir = image_dir
        self.figures = figures

    def footer(self, canvas, doc):
        width = doc.pageTemplate.pagesize[0]
        canvas.setStrokeColor(RULE)
        canvas.line(MARGIN, 34, width - MARGIN, 34)
        canvas.setFillColor(MUTED)
        canvas.setFont(_fonts()[0], 8)
        canvas.drawString(MARGIN, 20, footer_text())          # v1.1.0: the same footer on every report
        canvas.drawRightString(width - MARGIN, 20, f"{doc.page}")

    def page(self, wide=False):
        self.story.extend((NextPageTemplate("wide" if wide else "portrait"), PageBreak()))
        self.width = WIDE_WIDTH if wide else PORTRAIT_WIDTH

    def paragraph(self, value, kind="body"):
        if kind == "sub":
            self.story.append(CondPageBreak(66))
        self.story.append(Paragraph(_text(value), self.styles[kind]))

    def formula(self, markup):
        self.story.append(Paragraph(f'<font name="EP Math">{markup}</font>', self.styles["math"]))

    def table(self, headers, rows, ratios=None):
        headers = list(headers)
        styles = self.styles
        data = [[Paragraph(_text(x), styles["header"]) for x in headers]]
        data.extend([x if isinstance(x, Paragraph) else Paragraph(_text(x), styles["cell"]) for x in row] for row in rows)
        if len(data) == 1:
            return
        weights = ratios or [1] * len(headers)
        table = LongTable(data, colWidths=[self.width * weight / sum(weights) for weight in weights],
                          repeatRows=1, splitInRow=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), PALE),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7fafb")]),
            ("LINEBELOW", (0, 0), (-1, 0), 0.6, RULE),
            ("LINEBELOW", (0, -1), (-1, -1), 0.4, RULE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        self.story.extend((table, Spacer(1, 9)))

    def _plot_items(self, name, width, max_height):
        title, caption = PLOTS[name]
        image = Image(str(self.image_dir / f"{name}.png"))
        scale = min(width / image.imageWidth, max_height / image.imageHeight)
        image.drawWidth, image.drawHeight = image.imageWidth * scale, image.imageHeight * scale
        image.hAlign = "CENTER"
        return [Paragraph(_text(title), self.styles["sub"]), image,
                Paragraph(_text(caption), self.styles["small"]), Spacer(1, 5)]

    def plot(self, name, max_height):
        if name in self.figures:
            self.story.append(KeepTogether(self._plot_items(name, self.width, max_height)))

    def plot_pair(self, first, second):
        names = [name for name in (first, second) if name in self.figures]
        if names:
            col = self.width / len(names)
            plots = [self._plot_items(name, col - 12, 205) for name in names]
            self.story.append(LongTable([plots], colWidths=[col] * len(names), style=[
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))


def _summary(pages, bundle, explicit):
    ds, q, m, mg = bundle.dataset, bundle.quartic, bundle.map, bundle.merging
    info = bundle.run_info
    pages.paragraph(T("EP 擬合總報告", "EP fit report"), "title")
    pages.paragraph(f"{info.get('time', '')}  ·  " + T(f"分析版本 {info.get('version', '—')}", f"analysis version {info.get('version', '—')}"),
                    "small")
    span = T(f"{_number(ds.f_mhz.min())} 至 {_number(ds.f_mhz.max())} MHz", f"{_number(ds.f_mhz.min())} to {_number(ds.f_mhz.max())} MHz")
    sweep = (T(f"掃描範圍 {_number(ds.sweep.min())} 至 {_number(ds.sweep.max())} {ds.sweep_unit}",
               f"sweep {_number(ds.sweep.min())} to {_number(ds.sweep.max())} {ds.sweep_unit}")
             if ds.sweep is not None else T("單條 Trace", "single trace"))
    pages.table((T("量測資料", "Measurement"), T("設定與選取", "Settings and choice")), [
        (T("來源", "Source"), ds.source), (T("通道", "Channel"), ds.channel),
        (T("資料範圍", "Data range"), T(f"{span}（{ds.frequency_hz.size} 個頻率點）\n{sweep}（{ds.n_entries} 條掃描）",
                                     f"{span} ({ds.frequency_hz.size} frequency points)\n{sweep} ({ds.n_entries} sweeps)")),
        ("§4 Trace", q.trace_label if q and q.trace_label else T(f"第 {bundle.entry + 1} 條", f"trace {bundle.entry + 1}")),
        (T("背景處理", "Background"), NORMALISATIONS.get(bundle.normalisation, bundle.normalisation)),
        (T("參考檔", "Reference file"), info.get("reference") or "—"),
    ], (1, 3.9))
    pages.paragraph(T("分析結果", "Results"), "section")
    rows = []
    for key, result in (("quartic", q), ("map", m), ("merging", mg)):
        if key not in explicit:
            continue
        if result is None:
            rows.append((SECTIONS[key], T("執行未完成", "did not finish"), bundle.errors.get(key, T("沒有可用結果。", "No result."))))
            continue
        if key == "quartic":
            profile = q.reference.profile
            detail = (f"n = {_number(q.reference.fits['free'].values['n'])}{T('；', '; ')}95% CI "
                      f"{_ci_text(profile.ci, profile.open_low, profile.open_high)}{T('；', '; ')}"
                      f"ΔAIC(2−4) = {_number(q.reference.fits['n2'].aic - q.reference.fits['n4'].aic)}{T('。', '.')}")
        elif key == "map":
            from .fit_map import geometry_reading

            detail = T(f"配置 {geometry_reading(m)}；Δ* = {_number(m.delta_ep)} MHz；預測掃描值 {_number(m.current_ep)} {ds.sweep_unit}。",
                       f"geometry {geometry_reading(m)}; Δ* = {_number(m.delta_ep)} MHz; predicted sweep value {_number(m.current_ep)} {ds.sweep_unit}.")
        else:
            detail = mg.check.value if mg.check else T("可用雙凹陷掃描不足以判斷。", "Too few two-dip sweeps to judge.")
        verdict = (mg.check.verdict if mg.check else "INCONCLUSIVE") if key == "merging" else result.overall
        color = VERDICT_INK.get(verdict, "#172e3b")
        status = Paragraph(f'<font color="{color}">{escape(verdict)}<br/>{_text(VERDICTS.get(verdict, ""))}</font>',
                           pages.styles["header"])
        rows.append((SECTIONS[key], status, detail))
    pages.table((T("分析", "Analysis"), T("判定", "Verdict"), T("摘要", "Summary")), rows, (1.3, 1.05, 3.25))
    if m:
        pages.paragraph(T("§5 的總判定取模型比較與零點合併的較弱結果；各項 EP 條件在附錄另外列出。",
                          "The §5 verdict is the weaker of the model comparison and the zero merging; the EP conditions "
                          "are listed in the appendix."), "small")
    if q or m:
        pages.paragraph(T("主要結論", "Main conclusions"), "sub")
        for result in (q, m):
            if result:
                pages.paragraph(result.conclusion)
    if bundle.scaling_report is not None:
        pages.paragraph(T("此 Trace 附有單條精調，包含模型比較、殘差與窗口穩定性。",
                          "This trace has a single-trace refinement with model comparison, residuals and window stability."),
                        "small")


def _quick_guide(pages, bundle, explicit):
    q, m, mg = bundle.quartic, bundle.map, bundle.merging
    pages.page()
    pages.paragraph(T("擬合意義與快速解讀", "What the fits mean and how to read them"), "section")
    pages.paragraph(T("EP（例外點）對應兩個本徵值與本徵態同時合併的條件。這份報告從散射零點的"
                      "接近程度與量測共振線型找線索，以下說明各項分析的模型與判定。",
                      "An EP (exceptional point) is where two eigenvalues and their eigenstates merge together. This "
                      "report looks for it in how close the scattering zeros come and in the measured resonance line "
                      "shape; below are the model and the verdict of each analysis."))

    if q:
        pages.paragraph(T("§4  單條 Trace 的共振線型", "§4  Line shape of one trace"), "sub")
        pages.paragraph(T("以歸一化後的功率 R = |S|² 擬合共振凹陷，分別比較固定 n = 2、固定 n = 4 與 n 自由擬合。",
                          "The normalised power R = |S|² of the dip is fitted with n fixed to 2, fixed to 4, and n free."))
        pages.formula("R(f) = F + B<sub>0</sub>(1 + b<sub>1</sub>δ)"
                      " [δ<super>2</super> / |P(δ)|]<super>n/2</super>")
        pages.formula("δ = f − f<sub>0</sub>,  P(δ) = (δ + iΓ)<super>2</super>"
                      " − (s<sub>r</sub> + iqΓ)<super>2</super>")
        pages.paragraph(T("F 是底噪，B0 和 b1 描述背景，P 描述極點。共振附近 n = 2 是二次方，"
                          "n = 4 是雙零點預期的四次方。正的 ΔAIC（2−4）偏向四次方，再和 n 的信賴區間一起讀。",
                          "F is the floor, B0 and b1 the background, P the poles. Near resonance n = 2 is quadratic and "
                          "n = 4 the quartic expected of a double zero. A positive ΔAIC (2−4) favours the quartic; read it "
                          "together with the interval of n."))
        pages.paragraph(T("§4 的 PASS 代表這條 Trace 在採用的擬合窗口和門檻內支持四次方線型。",
                          "PASS in §4 means this trace supports the quartic line shape within the windows and thresholds used."),
                        "small")

    if m:
        pages.paragraph(T("§5  用整張二維掃描找零點", "§5  Finding the zeros with the whole 2D sweep"), "sub")
        pages.paragraph(T("同時擬合頻率和掃描軸上的複數量測，利用振幅與相位比較雙 YIG 配置及無耦合模型。",
                          "The complex data over frequency and the sweep axis are fitted together, using magnitude and phase "
                          "to compare the two-YIG geometries and a model without coupling."))
        pages.formula("S<sub>fit</sub>(f,u) = B(f) det(f I<sub>2</sub> − H<sub>RZ</sub>)"
                      " / det(f I<sub>2</sub> − H<sub>res</sub>)")
        pages.formula("f<sub>2</sub>(u) = c u + f<sub>off</sub>,  Δ<sub>21</sub> = f<sub>2</sub> − f<sub>1</sub>")
        pages.paragraph(T("u 是掃描值，I₂ 是二階單位矩陣，B(f) 含背景增益、相位與延遲。"
                          "分子給出零點，分母給出極點；Δ* 是模型找到的兩個零點最接近處。"
                          "須一起看模型比較、零點是否靠近實軸與殘差。",
                          "u is the sweep value, I₂ the 2×2 identity, and B(f) holds the background gain, phase and delay. "
                          "The numerator gives the zeros and the denominator the poles; Δ* is where the model's two zeros "
                          "come closest. Read it with the model comparison, how close the zeros are to the real axis, and "
                          "the residuals."))
        pages.paragraph(T("Δ* 對應的掃描值可用來選擇要回查的量測區域。各項 EP 條件的偏差及誤差列於附錄。",
                          "The sweep value at Δ* tells where to look again in the measurement. The deviation and error of "
                          "each EP condition are in the appendix."), "small")

    if mg:
        automatic = T("（隨 §5 自動產生）", " (made with §5)") if "merging" not in explicit else ""
        pages.paragraph(T(f"§6  追蹤量測凹陷的間距{automatic}", f"§6  Tracking the spacing of the measured dips{automatic}"), "sub")
        pages.paragraph(T("逐條掃描找出兩個凹陷，計算頻率間距，再檢查間距有沒有隨失諧呈現根號行為。",
                          "The two dips are found in every sweep, their frequency spacing is computed, and the spacing is "
                          "checked for square-root behaviour against the detuning."))
        delta = "Δ<sub>21</sub>" if mg.delta_is_frequency else "u − u<sub>0</sub>"
        pages.formula(f"d<sub>dip</sub> = f<sub>dip,2</sub> − f<sub>dip,1</sub>"
                      f" ∝ |{delta}|<super>α</super>")
        basis = (T("橫軸使用頻率失諧。", "The x axis is the frequency detuning.") if mg.delta_is_frequency
                 else T("橫軸使用相對掃描值，u₀ 是參考掃描位置。", "The x axis is the relative sweep value; u₀ is the reference sweep position."))
        pages.paragraph(basis + T(" α 接近 0.5 支持量測凹陷的根號型分裂。"
                                  "只看到一個凹陷的掃描可用來看合併，間距擬合使用有兩個凹陷的掃描。",
                                  " α near 0.5 supports a square-root splitting of the measured dips. Sweeps with one dip "
                                  "show the merging; the spacing fit uses sweeps with two dips."))
        detail = (T(f"本次 α = {_number(mg.fit['alpha'])}，§6 為 {mg.check.verdict}（{VERDICTS[mg.check.verdict]}）。",
                    f"This run: α = {_number(mg.fit['alpha'])}, §6 is {mg.check.verdict} ({VERDICTS[mg.check.verdict]}).")
                  if mg.check else T(f"本次只有 {mg.fit['n']} 條可用於間距擬合的雙凹陷掃描，證據不足以判定。",
                                     f"Only {mg.fit['n']} two-dip sweeps could be used for the spacing fit; not enough to judge."))
        pages.paragraph(detail, "small")

    pages.paragraph(T("判定怎麼讀", "How to read the verdicts"), "sub")
    pages.paragraph(T("PASS 為達到該項門檻。WARN 為有警訊，請看對應檢定。FAIL 為未達門檻。"
                      "INCONCLUSIVE 為資料或模型比較的證據不足。",
                      "PASS: the threshold is met. WARN: a warning sign; see that check. FAIL: the threshold is not met. "
                      "INCONCLUSIVE: the data or the model comparison do not give enough evidence."), "small")


def _data_and_quartic(pages, bundle):
    q = bundle.quartic
    pages.page()
    pages.paragraph(T("資料與前處理", "Data and preprocessing"), "section")
    for note in bundle.notes:
        pages.paragraph(note, "small")
    if not q:
        return
    pages.table((T("項目", "Item"), T("資訊", "Detail")), [
        (T("Trace 選擇理由", "Why this trace"), q.selection_reason or "—"),
        (T("噪聲來源", "Noise from"), q.noise.source),
        (T("噪聲估計", "Noise estimate"), f"σS = {_number(q.noise.sigma_c)}{T('；遠端', '; far')} σR = {_number(q.noise.sigma_r_far)}"),
        (T("動態範圍／底噪", "Dynamic range / floor"), f"{_number(q.dynamic_range_db)} dB{T('；', '; ')}F / B0 = {_number(q.floor_ratio)}"),
        (T("初步擬合", "Preliminary fit"), f"f0 = {_number(q.prelim.values['f0'])} MHz{T('；', '; ')}Γ = {_number(q.prelim.values['Gamma'])} MHz"),
    ], (1, 3.85))
    for warning in q.warnings:
        pages.paragraph(warning, "small")
    if math.isfinite(q.noise.sigma_c):
        pages.formula("σ<sub>R</sub><super>2</super> = 4σ<sub>S</sub><super>2</super>R + 4σ<sub>S</sub><super>4</super>")
    pages.story.append(CondPageBreak(265))
    pages.paragraph(SECTIONS["quartic"], "section")
    pages.formula("|S|<super>2</super> − F ∝ |f − f<sub>0</sub>|<super>n</super>")
    pages.plot("fig_quartic_fit", 235)
    pages.page()
    pages.paragraph(T("§4 指數檢定與殘差", "§4 Exponent tests and residuals"), "section")
    pages.plot_pair("fig_loglog_slope", "fig_profile_n")
    pages.plot("fig_residuals", 224)
    windows = []
    for window in q.windows:
        if window.fits and window.profile:
            n2, n4, free = (window.fits[name] for name in ("n2", "n4", "free"))
            profile = window.profile
            windows.append((window.k, _number(free.values["n"]), _ci_text(profile.ci, profile.open_low, profile.open_high),
                            _number(n2.aic - n4.aic), _number(n4.chi2_red)))
    pages.table((T("窗口 k", "Window k"), T("自由 n", "Free n"), T("n 的 95% CI", "95% CI of n"), "ΔAIC (2−4)",
                 T("約化 χ² (n=4)", "Reduced χ² (n=4)")), windows, (1, 1, 1.6, 1.15, 1.4))


def _geometry_reading(m):
    from .fit_map import geometry_reading

    return geometry_reading(m)


def _map(pages, bundle):
    m, unit = bundle.map, bundle.dataset.sweep_unit
    pages.page(wide=True)
    pages.paragraph(SECTIONS["map"], "section")
    cal = m.calibration
    pages.table((T("項目", "Item"), T("結果", "Result")), [
        (T("配置與判定", "Geometry and verdict"), f"{_geometry_reading(m)} · {m.overall}"),
        (T("掃描軸換算", "Sweep conversion"), f"{cal.source}{T('；', '; ')}c = {_number(cal.c)}{T('，', ', ')}f_off = {_number(cal.f_off)} MHz"
                       + (T(f"，二次項 c2 = {_number(cal.c2)}", f", quadratic c2 = {_number(cal.c2)}") if cal.order == 2 else "")),
        (T("預測 EP 位置", "Predicted EP position"), T(f"Δ* = {_number(m.delta_ep)} MHz；掃描值 {_number(m.current_ep)} {unit}",
                                                     f"Δ* = {_number(m.delta_ep)} MHz; sweep value {_number(m.current_ep)} {unit}")),
        (T("最近的量測 Trace", "Closest measured trace"),
         T(f"分析區段內第 {m.ep_entry + 1} 條；Δ21 = {_number(m.delta_trace)} MHz",
           f"trace {m.ep_entry + 1} of the analysed segment; Δ21 = {_number(m.delta_trace)} MHz") if m.ep_entry >= 0 else "—"),
    ], (1, 4.4))
    pages.plot("fig_map_fit", 290)
    pages.page()
    pages.paragraph(T("§5 零點、極點及分裂", "§5 Zeros, poles and splitting"), "section")
    pages.formula("|z<sub>2</sub> − z<sub>1</sub>| ∝ |Δ<sub>21</sub> − Δ<super>*</super>|<super>α</super>")
    pages.plot("fig_complex_plane", 226)
    pages.plot("fig_sqrt_scaling", 215)
    if m.single is not None:
        single = m.single
        pages.paragraph(T(f"單顆 YIG 1（分析區段第 {single.entry + 1} 條）", f"YIG 1 alone (trace {single.entry + 1} of the segment)")
                        + f" f1 = {_number(single.f1)}{T('，', ', ')}γ1 = {_number(single.g1)}{T('，', ', ')}κ1 = {_number(single.k1)} MHz{T('。', '.')}")
    for warning in m.warnings:
        pages.paragraph(warning, "small")


def _merging(pages, bundle, automatic):
    mg = bundle.merging
    pages.page()
    pages.paragraph(T("附錄  §6 W 形合併（隨 §5 自動產生）", "Appendix  §6 W-shape merging (made with §5)") if automatic
                    else SECTIONS["merging"], "section")
    if mg.delta_is_frequency:
        pages.formula("d<sub>dip</sub> ∝ |Δ<sub>21</sub>|<super>α</super>")
        axis = T("頻率失諧（MHz）", "frequency detuning (MHz)")
    else:
        pages.formula("d<sub>dip</sub> ∝ |I − I<sub>0</sub>|<super>α</super>")
        unit = bundle.dataset.sweep_unit or T("原掃描單位", "sweep unit")
        axis = T(f"掃描值相對差（{unit}）", f"relative sweep value ({unit})")
    pages.table((T("項目", "Item"), T("結果", "Result")), [
        (T("間距擬合橫軸", "Spacing fit x axis"), axis),
        (T("指數 α", "Exponent α"), _number(mg.fit["alpha"])),
        (T("指數誤差", "Exponent error"), _number(mg.fit["alpha_err"])),
        (T("納入擬合的掃描數", "Sweeps in the fit"), mg.fit["n"]),
        ("ΔAIC", _number(mg.fit["d_aic"])),
        (T("判定", "Verdict"), mg.check.verdict if mg.check else T("無法判斷", "inconclusive")),
    ], (1, 3))
    pages.plot("fig_W_merging", 240)
    for warning in mg.warnings:
        pages.paragraph(warning, "small")


def _fit_tables(pages, name, headers, rows):
    quartic = name == "table_quartic.csv"
    columns = list(zip(*rows, strict=True))
    identity = ["k", "model"] if quartic else ["model", "stage"]
    fields = dict(zip(headers, columns, strict=True))
    params = [key for key in headers if f"{key}_err" in fields]
    short_names = {"f0": "f0 (MHz)", "Gamma": "Γ (MHz)", "f1": "f1 (MHz)", "f_off": "f_off (MHz)",
                   "g1": "γ1 (MHz)", "g2": "γ2 (MHz)", "k1": "κ1 (MHz)", "k2": "κ2 (MHz)"}
    for start in range(0, len(params), 8):
        subset = params[start:start + 8]
        pages.paragraph(TABLES[name] + (T(f"（{start // 8 + 1}）", f" ({start // 8 + 1})") if len(params) > 8 else ""), "sub")
        joined = [(f"{value}\n± {err}" if err != "—" else value for value, err in zip(fields[key], fields[f"{key}_err"]))
                  for key in subset]
        pages.table([*(key for key in identity), *(short_names.get(key, key) for key in subset)],
                    zip(*(fields[key] for key in identity), *joined, strict=True),
                    [1.05, 1.45] + [1] * len(subset))
    remaining = [key for key in headers if key not in identity and key not in params and not key.endswith("_err")]
    labels = BiDict({"half_width_MHz": ("半窗口 MHz", "Half window MHz"), "points": ("點數", "Points"),
                     "n_CI_low": ("n 區間下限", "n interval low"), "n_CI_high": ("n 區間上限", "n interval high"),
                     "issue": ("備註", "Note"), "starts_agree": ("收斂起點", "Starts agreeing"), "chi2": "χ²",
                     "chi2_red": ("約化 χ²", "Reduced χ²")})
    pages.paragraph(T("§4 擬合窗口與統計", "§4 Fit windows and statistics") if quartic
                    else T("§5 模型比較統計", "§5 Model comparison statistics"), "sub")
    pages.table([labels.get(key, key) for key in (*identity, *remaining)],
                zip(*(fields[key] for key in (*identity, *remaining)), strict=True))


def _scaling(pages, scaling):
    trace, result = scaling.trace, scaling.result
    settings = result.settings
    used = trace.frequency[result.used] / 1e9
    start, stop = (value / 1e9 for value in settings.bounds)
    noise_floor = T("未指定", "not set") if settings.noise is None else _number(settings.noise)
    pages.page()
    pages.paragraph(T("單條精調（EP Scaling）", "Single-trace refinement (EP Scaling)"), "section")
    pages.paragraph(scaling.source, "small")
    pages.paragraph(T("以同一頻段比較二次、四次、自由指數與二次加四次模型。模型與標準分析 §4 同一族（零點、極點對與線型傾斜），"
                      "|Δf| 很小時就是局部冪次律 A|Δf|ⁿ，因此可以用整個凹陷擬合，不會像單純冪次律那樣把 n 估低。",
                      "Quadratic, quartic, free-exponent and quadratic-plus-quartic models are compared over one band. "
                      "They are the §4 line family (zero, pole pair and tilt); for small |Δf| each is the local law "
                      "A|Δf|ⁿ, so the whole dip can be fitted without the low n a bare power law gives."), "body")
    y = "P" if trace.linear_power else "Y"
    pages.formula(f"{y} = {y}<sub>0</sub> + (1 + b<sub>1</sub>Δf) · A u<super>n/2</super>,  "
                  f"u = Δf<super>2</super>|p(0)| / |p(Δf)|,  p = (Δf + iΓ)<super>2</super> − s<super>2</super>")
    pages.formula(f"{y} = {y}<sub>0</sub> + (1 + b<sub>1</sub>Δf) · (A<sub>2</sub>u + A<sub>4</sub>u<super>2</super>)")
    pages.paragraph(T("Δf = f − f₀，以 MHz 為單位；s = s_r + i·q·Γ。單純冪次律（u = Δf²）也會擬合，AICc 沒有明顯較好時就用它；"
                      "線性功率的底值 P₀ 不小於 0。當 Y 為線性功率時，可比較 n = 2 與 n = 4 的尺度行為。",
                      "Δf = f − f₀ in MHz; s = s_r + i·q·Γ. The bare law (u = Δf²) is fitted too and used unless the pole "
                      "family is clearly better by AICc; for linear power P₀ is kept ≥ 0. When Y is linear power, the "
                      "n = 2 and n = 4 scaling can be compared."), "small")
    conditions = T(f"中心{'固定' if settings.fix_center else '自由'}、"
                   f"底值{'固定為 0' if settings.zero_offset else '自由'}、"
                   f"噪聲門檻 {noise_floor}"
                   f"{'（已排除門檻下樣本）' if settings.exclude_noise else ''}",
                   f"centre {'fixed' if settings.fix_center else 'free'}, "
                   f"floor {'fixed at 0' if settings.zero_offset else 'free'}, "
                   f"noise threshold {noise_floor}"
                   f"{' (samples below it left out)' if settings.exclude_noise else ''}")
    pages.table((T("設定", "Setting"), T("本次輸入", "This run")), [
        (T("資料來源", "Data from"), scaling.input_source),
        (T("轉換與 Y", "Transform and Y"), f"{trace.transform} · {trace.y_label}"),
        (T("X／Y 公式", "X / Y formulas"), f"X = {scaling.formulas[0] or 'x'}{T('；', '; ')}Y = {scaling.formulas[1] or 'y'}"),
        (T("範圍", "Range"), T(f"設定 {start:.9f} 至 {stop:.9f} GHz\n使用 {used.min():.9f} 至 {used.max():.9f} GHz（{len(used)} 點）",
                              f"set {start:.9f} to {stop:.9f} GHz\nused {used.min():.9f} to {used.max():.9f} GHz ({len(used)} points)")),
        (T("擬合條件", "Fit conditions"), conditions),
        (T("診斷模型", "Model checked"), SCALING_MODELS[settings.primary]),
    ], (1, 3.5))
    pages.paragraph(T("模型比較", "Model comparison"), "sub")
    pages.table((T("模型", "Model"), "f0 (GHz)", "n", "95% CI (n)", "RMSE", "AICc／BIC"), [
        (SCALING_MODELS[name], f"{fit.center / 1e9:.9f}", _number(fit.exponent),
         _ci_text(fit.interval("exponent")) if name == "free" else "—",
         _number(fit.rmse), f"{_number(fit.aicc)}／{_number(fit.bic)}")
        for name, fit in result.fits.items()
    ], (1.35, 1.3, .65, 1.35, .9, 1.4))
    pages.table((T("模型", "Model"), f"{y}₀", T("A（Mixed 為 A₄）", "A (A₄ for Mixed)"), T("A₂（Mixed）", "A₂ (Mixed)"),
                 "Γ (MHz)", "R²"), [
        (SCALING_MODELS[name], _number(fit.offset), _number(fit.amplitude),
         _number(fit.quadratic) if name == "mixed" else "—", _number(fit.gamma) if math.isfinite(fit.gamma) else "∞",
         _number(fit.r2))
        for name, fit in result.fits.items()
    ], (1.2, .95, 1.3, 1.05, .8, .75))
    pages.paragraph(result.assessment(), "small")
    issues = {**result.failures, **{name: fit.issue for name, fit in result.fits.items() if fit.issue}}
    for name, issue in issues.items():
        pages.paragraph(f"{SCALING_MODELS[name]} · {issue}", "small")
    pages.paragraph(T("完整係數、排除點數和各窗口數值可從附件的 table_ep_scaling.csv 取得。",
                      "All coefficients, left-out points and window values are in the attached table_ep_scaling.csv."), "small")
    pages.page()
    pages.paragraph(T("單條精調圖表", "Single-trace refinement plots"), "section")
    pages.plot("fig_ep_scaling_fit", 275)
    pages.plot_pair("fig_ep_scaling_loglog", "fig_ep_scaling_windows")
    if result.log:
        labels = BiDict({"Low frequency": ("低頻側", "low side"), "High frequency": ("高頻側", "high side"),
                         "Combined": ("合併", "combined")})
        slopes = T("；", "; ").join(T(f"{labels.get(side, side)} {_number(item.slope)}（{item.count} 點）",
                                      f"{labels.get(side, side)} {_number(item.slope)} ({item.count} points)")
                                    for side, item in result.log.sides.items())
        pages.paragraph(T(f"局部雙對數斜率  {slopes}", f"Local log–log slope  {slopes}"), "small")
        if result.log.corrected:
            pages.paragraph(T("雙對數圖扣掉了線型傾斜和極點：縱軸 (P − P₀)/(1 + b₁δ)，橫軸 δ_eff = √u，冪次律在整個凹陷是一條斜率 n 的直線；"
                              "在 3σ 噪聲以內的點畫成空心，不計入斜率（σ 由資料本身的二階差分估計）。",
                              "The log–log axes divide out the tilt and the poles: y = (P − P₀)/(1 + b₁δ), x = δ_eff = √u, so the "
                              "power law is one straight line of slope n over the whole dip; points within 3σ of the noise "
                              "are hollow and left out of the slopes (σ from the samples' own second differences)."), "small")
    if result.taylor:
        pages.page()
        pages.paragraph(T("複數 Taylor 診斷", "Complex Taylor check"), "section")
        pages.formula("S = C<sub>0</sub> + C<sub>1</sub>Δf + C<sub>2</sub>Δf<super>2</super> + …")
        taylor = result.taylor.phase_aligned() if scaling.phase_aligned else result.taylor
        pages.paragraph(T("係數已依 C2 旋轉相位。", "The coefficients are phase-rotated by C2.") if scaling.phase_aligned
                        else T("係數以輸入資料的相位為基準。", "The coefficients keep the phase of the input data."), "small")
        pages.table((T("係數", "Coefficient"), T("實部", "Real"), T("虛部", "Imaginary"), T("SE（實部）", "SE (real)"),
                     T("SE（虛部）", "SE (imaginary)")), [
            (f"C{i}", _number(value.real), _number(value.imag), _number(errors[0]), _number(errors[1]))
            for i, (value, errors) in enumerate(zip(taylor.coefficients, taylor.stderr, strict=True))
        ])
        pages.plot("fig_ep_scaling_taylor", 310)
    elif result.taylor_issue:
        pages.paragraph(result.taylor_issue, "small")


def _appendix(pages, bundle, tables, limitations):
    pages.page(wide=True)
    pages.paragraph(T("附錄  完整數值與判定", "Appendix  All values and verdicts"), "section")
    pages.paragraph(T("參數表每格先列估計值，再列可用的誤差。完整精度保存在 PDF 的附件。",
                      "Each parameter cell lists the estimate, then its error where there is one. Full precision is in "
                      "the PDF attachment."), "small")
    for table in tables:
        name = table.name
        with table.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream)
            headers = next(reader, [])
            rows = [[_cell(value) for value in row] for row in reader]
        if not rows:
            continue
        if name == "table_checks.csv":
            pages.paragraph(TABLES[name], "sub")
            pages.table((T("分析", "Analysis"), T("項目", "Item"), T("數值", "Value"), T("門檻", "Threshold"),
                         T("判定", "Verdict"), T("備註", "Note")), rows, (1, 2.4, 2.75, 2.3, 1.15, 1.95))
        elif name == "table_conditions.csv":
            pages.paragraph(TABLES[name], "sub")
            pages.table(headers, rows, (2.5, 1, 1, 1, 1, 1.25, 0.8))
        else:
            _fit_tables(pages, name, headers, rows)
    pages.page()
    pages.paragraph(T("附錄  執行設定與作圖資料", "Appendix  Run settings and plot data"), "section")
    info = bundle.run_info
    pages.paragraph(f"Seed {info.get('seed', '—')}  ·  " + T(f"執行時間 {info.get('elapsed_s', '—')} 秒",
                                                           f"run time {info.get('elapsed_s', '—')} s"))
    pages.paragraph(T(f"PDF 的附件面板可取出 {ATTACHMENT}，包含原始精度的結果表、報告、執行設定及逐點作圖 CSV。",
                      f"The PDF attachment {ATTACHMENT} holds the full-precision tables, the report, the run settings "
                      "and the plot data as CSV, point by point."))
    if limitations:
        pages.paragraph(T("限制與注意事項", "Limitations and notes"), "sub")
        for line in limitations:
            pages.paragraph(line.removeprefix("- "), "small")
    pages.paragraph(T("分析參數", "Analysis parameters"), "sub")
    pages.table((T("設定", "Setting"), T("欄位", "Field"), T("值", "Value")), (
        (LABELS.get(key, "—"), key, value)
        for key, value in info.get("config", {}).items()
    ), (2.15, 1.65, 1.05))


def config_of(bundle):
    """The analysis settings this result was made with (their thresholds are quoted in the answers)."""
    from dataclasses import fields

    from .config import CPAEPConfig

    saved = bundle.run_info.get("config") or {}
    known = {f.name for f in fields(CPAEPConfig)}
    try:
        return CPAEPConfig(**{k: tuple(v) if isinstance(v, list) else v for k, v in saved.items() if k in known})
    except Exception:  # noqa: BLE001 - an older or partial record: the defaults
        return CPAEPConfig()


def faq_pages(pages, questions, note=None) -> None:
    """A "Frequently asked questions" section (shared by the EP, General and Topic reports)."""
    pages.page()
    pages.paragraph(T("常見問題", "Frequently asked questions"), "section")
    pages.paragraph(note or T("看報告時最常被問到的問題；數值門檻是這份結果實際使用的設定。",
                              "The questions most often asked about these results; thresholds are the settings this "
                              "result used."), "small")
    for question, answer in questions:
        pages.paragraph(question, "sub")
        pages.paragraph(answer)


def write_pdf(bundle, target, figures, tables, limitations, *, image_dir, metadata_files):
    explicit = set(bundle.run_info.get("sections", ("quartic",)))
    with TemporaryDirectory(prefix=".ep-report-", dir=target.parent) as staging:
        staging = Path(staging)
        pages = _Pages(staging / "layout.pdf", image_dir, figures)
        _summary(pages, bundle, explicit)
        _quick_guide(pages, bundle, explicit)
        _data_and_quartic(pages, bundle)
        if bundle.map:
            _map(pages, bundle)
        if bundle.merging:
            _merging(pages, bundle, automatic="merging" not in explicit)
        if bundle.scaling_report is not None:
            _scaling(pages, bundle.scaling_report)
        from ..faq import scaling_faq

        faq_pages(pages, ep_faq(config_of(bundle))
                  + (scaling_faq() if bundle.scaling_report is not None else []))       # v1.1.0: the questions people ask
        _appendix(pages, bundle, tables, limitations)
        pages.doc.build(pages.story)

        data_path = staging / ATTACHMENT
        write_data_archive(data_path, bundle, figures, (*tables, *metadata_files))
        writer = PdfWriter(clone_from=staging / "layout.pdf")
        writer.pdf_header = "%PDF-1.7"
        writer.add_attachment(ATTACHMENT, data_path.read_bytes())
        temporary = staging / "report.pdf"
        writer.write(temporary)
        temporary.replace(target)
