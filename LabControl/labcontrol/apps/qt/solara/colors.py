"""Solara 的顏色表 → 量測程式的顏色名稱（theme.LIGHT / DARK 的鍵、labmonitor.style 的 tokens）。

原則：介面跟著光影；**數據圖也跟著變色**（使用者 2026-12-06 決定）——跟讀檔程式「圖表跟著介面」一樣，
底色用 Solara 的畫布色、往文件色調亮 10%（圖表比背景亮一點），座標軸用次要文字色。曲線顏色與
狀態色（成功 / 警告 / 錯誤）維持原本的，只看 Solara 現在是亮還是暗。
"""
from __future__ import annotations

from typing import Dict

from .light import SolaraPalette, _hex, _mix, _rgb


#: 圖表底色：畫布色往文件色 10%（讀檔程式 app/theme.py PLOT_TINT_EASE）
PLOT_TINT_EASE = 0.10


def blend(a: str, b: str, t: float) -> str:
    return _hex(_mix(_rgb(a), _rgb(b), t))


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
    return t
