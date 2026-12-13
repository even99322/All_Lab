"""Solara 的顏色表 → 量測程式的顏色名稱（theme.LIGHT / DARK 的鍵、labmonitor.style 的 tokens）。

原則：介面跟著光影；**數據圖也跟著變色**（使用者 2026-12-06 決定）——跟讀檔程式「圖表跟著介面」一樣，
底色用 Solara 的畫布色、往文件色調亮 10%（圖表比背景亮一點），座標軸用次要文字色。曲線顏色與
狀態色（成功 / 警告 / 錯誤）維持原本的，只看 Solara 現在是亮還是暗。
"""
from __future__ import annotations

from typing import Dict, Iterable

from .light import SolaraPalette, _hex, _mix, _rgb


#: 圖表底色：畫布色往文件色 10%（讀檔程式 app/theme.py PLOT_TINT_EASE）
PLOT_TINT_EASE = 0.10


def blend(a: str, b: str, t: float) -> str:
    return _hex(_mix(_rgb(a), _rgb(b), t))


# ---- 1.0.41：辨識度保底 ------------------------------------------------------------------------
# 清晨（約 06:00–07:00）、黃昏（約 18:30–19:00）的背景介於亮暗之間，原本的文字 / 座標軸 / 曲線顏色會太淡
# （例：06:15 座標軸 2.6 : 1、強調色 1.4 : 1）。這裡把前景色往黑或白推到夠清楚為止（WCAG 對比）。
TEXT_MIN = 4.5          # 一般文字、座標軸數字
UI_MIN = 3.0            # 強調色、曲線、狀態色（圖形與大字）
FAINT_MIN = 2.2         # 停用的文字：故意淡，但還看得到


def _lum(hex_color: str) -> float:
    def f(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (v / 255 for v in _rgb(hex_color)[:3])
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def readable(fg: str, bgs: Iterable[str], minimum: float) -> str:
    """fg 對每個 bg 的對比都 ≥ minimum；不夠就往黑或白（對比較大的那邊）一點一點推。"""
    bgs = [b for b in bgs if b]
    if not bgs or min(contrast(fg, b) for b in bgs) >= minimum:
        return fg
    toward = "#000000" if min(contrast("#000000", b) for b in bgs) >= min(contrast("#FFFFFF", b) for b in bgs) \
        else "#FFFFFF"
    best = fg
    for k in range(1, 21):
        best = blend(fg, toward, k / 20)
        if min(contrast(best, b) for b in bgs) >= minimum:
            break
    return best


def _guard(c: Dict[str, str], rules) -> None:
    for keys, bg_keys, minimum in rules:
        bgs = [c[k] for k in bg_keys if k in c]
        for k in keys:
            if k in c:
                c[k] = readable(c[k], bgs, minimum)


_THEME_RULES = (
    (("text", "title"), ("window", "panel", "base", "button", "alt", "tooltip"), TEXT_MIN),
    (("text2", "muted", "node_text", "port"), ("window", "panel", "base", "node", "canvas"), TEXT_MIN),
    (("disabled",), ("window", "panel", "base"), FAINT_MIN),
    (("plot_fg",), ("plot_bg",), TEXT_MIN),
    (("curve", "ok", "warn", "orange", "err", "hl", "accent"), ("plot_bg", "window", "panel"), UI_MIN),
)
_TOKEN_RULES = (
    (("text", "sel_text"), ("bg", "surface", "surface2", "input", "list", "list_alt", "tooltip", "toolbar"), TEXT_MIN),
    (("muted", "arrow"), ("bg", "surface", "input", "list"), TEXT_MIN),
    (("faint",), ("bg", "surface", "input"), FAINT_MIN),
    (("accent",), ("bg", "surface", "input"), UI_MIN),
)


def theme_colors(p: SolaraPalette, classic_light: Dict[str, str], classic_dark: Dict[str, str]) -> Dict[str, str]:
    """theme.c(...) 用的顏色（鍵跟 theme.LIGHT 一樣）。"""
    base = dict(classic_dark if p.dark else classic_light)      # 狀態色、曲線顏色照原本的
    base.update({
        "window": p.bg, "base": p.field, "alt": p.recess, "button": p.raised,
        "panel": p.surface, "panel_head": p.surface, "wrap": p.bg, "border": p.seam,
        "text": p.ink, "title": p.ink, "text2": blend(p.ink, p.sub, 0.45), "muted": p.sub, "disabled": p.faint,
        "accent": p.accent, "highlight": p.accent, "tooltip": p.surface,
        # 流程圖的畫布、節點是介面的一部分：跟著光影
        "canvas": p.canvas, "grid": blend(p.canvas, p.seam, 0.55), "node": p.raised, "node_start": p.recess,
        "node_border": p.seam, "node_text": p.ink, "port": p.sub, "edge": blend(p.sub, p.seam, 0.3),
        # 數據圖（量測監控、即時數據、熱圖、試算圖）
        "plot_bg": blend(p.canvas, p.editor, PLOT_TINT_EASE), "plot_fg": p.sub,
    })
    _guard(base, _THEME_RULES)
    base["highlight"] = base["accent"]
    return base


def style_tokens(p: SolaraPalette, classic_light: Dict[str, str], classic_dark: Dict[str, str]) -> Dict[str, str]:
    """labmonitor.style 的 tokens（全程式的 stylesheet 與 Qt 調色盤）。"""
    t = dict(classic_dark if p.dark else classic_light)
    r, g, b = _rgb(p.accent)
    t.update({
        "bg": p.bg, "surface": p.surface, "surface2": p.raised, "input": p.field, "list": p.field,
        "list_alt": p.recess, "border": p.seam, "strong": blend(p.seam, p.ink, 0.25), "text": p.ink,
        "muted": p.sub, "faint": p.faint, "accent": p.accent, "accent_hover": blend(p.accent, "#FFFFFF", 0.18),
        "accent_soft": f"rgba({r},{g},{b},0.16)", "sel": p.selected, "sel_text": p.ink, "tooltip": p.surface,
        "toolbar": p.recess, "arrow": p.sub,
    })
    _guard(t, _TOKEN_RULES)
    t["accent_hover"] = blend(t["accent"], "#FFFFFF", 0.18)
    r, g, b = _rgb(t["accent"])[:3]
    t["accent_soft"] = f"rgba({r},{g},{b},0.16)"
    return t
