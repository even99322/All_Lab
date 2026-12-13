"""淺色 / 深色外觀（0.0.6）；1.0.36 起分兩種風格。

風格（只能在「設定 → 外觀」換）：
* 經典（classic）：淺色 / 深色 / 跟隨系統（settings.yaml app.theme）
* Solara｜日影（solara）：淺色（日光，09:00）/ 深色（月光，22:30）/ 時刻變換（跟著現在的時間）
  （settings.yaml app.solara）；介面顏色、天空光層、數據圖都跟著光源（1.0.41：每個時段都保證文字、曲線看得清楚）。
工具列按鈕在目前風格的三種模式之間輪流：深色 → 跟隨系統（Solara：時刻變換）→ 淺色 → 深色…

用法
----
* 啟動時 ``theme.apply(app)``：依 ``settings.yaml app.theme``（light | dark | system）設定 Qt 調色盤。
* 需要顏色的地方用語意名稱取色：``theme.c("err")``（字串，給 stylesheet / HTML）、``theme.qc("text")``（QColor）。
  不要再寫死 ``#495057`` 這類顏色 —— 深色模式會看不見。
* 一般文字 / 背景優先用 Qt 調色盤（stylesheet 寫 ``palette(text)``、``palette(base)``），切換時會自動更新。
* 自己畫的東西（流程圖、pyqtgraph 圖表）用 ``theme.on_change(obj, fn)`` 登記：現在呼叫一次，之後每次切換再呼叫；
  obj 被刪除後自動取消登記。
* ``theme.set_mode("dark")`` 即時切換所有視窗，並寫回 ``LAB/settings.yaml``。
* 淡色底（提示框、修改中欄位）用 ``theme.tint("ok")`` —— 半透明，兩種模式都適用。

新增顏色：在 ``LIGHT`` 與 ``DARK`` 兩個表都加同一個名稱。
"""
from __future__ import annotations

import logging
import weakref
from typing import Any, Callable, Dict, List, Optional, Tuple

from PyQt6 import QtCore, QtGui, QtWidgets

MODES = ("light", "dark", "system")
MODE_LABEL = {"light": "☀ 淺色", "dark": "🌙 深色", "system": "🖥 跟隨系統"}
STYLES = ("classic", "solara")
STYLE_LABEL = {"classic": "經典", "solara": "Solara｜日影"}
SOLARA_MODES = ("moonlight", "solar", "daylight")
SOLARA_LABEL = {"daylight": "☀ 淺色（日光）", "moonlight": "🌙 深色（月光）", "solar": "🌗 時刻變換（跟著時間）"}
#: 工具列按鈕輪流的順序（深色 → 中間那一種 → 淺色 → 深色…）
CYCLE = {"classic": ("dark", "system", "light"), "solara": ("moonlight", "solar", "daylight")}
ICON = {"dark": "🌙", "system": "🖥", "light": "☀", "moonlight": "🌙", "solar": "🌗", "daylight": "☀"}

#: 語意顏色（兩個表的名稱必須相同）。0.0.19 起和讀檔模塊（LabLogViewer 2.0 app/palette.py）同一套顏色
LIGHT: Dict[str, str] = {
    "window": "#F7F4EE", "base": "#FFFFFF", "alt": "#F1F3F5", "button": "#F8FAFC",
    "panel": "#FFFFFF", "panel_head": "#FFFFFF", "wrap": "#F7F4EE", "border": "#BDCDE1",
    "text": "#1D1D1F", "title": "#1D1D1F", "text2": "#3F4448", "muted": "#6B7075", "disabled": "#A3A8AD",
    "accent": "#297FA8", "curve": "#2563eb", "ok": "#16a34a", "warn": "#d97706", "orange": "#f08c00",
    "err": "#dc2626", "hl": "#0d9488",
    "canvas": "#F7F4EE", "grid": "#E6E2D9", "node": "#FFFFFF", "node_start": "#F1F3F5",
    "node_border": "#BDCDE1", "node_text": "#3F4448", "port": "#6B7075", "edge": "#8A9AAE",
    "plot_bg": "#FFFFFF", "plot_fg": "#606A73", "highlight": "#297FA8", "tooltip": "#FFFFFF",
}
DARK: Dict[str, str] = {
    "window": "#0B0F14", "base": "#10171E", "alt": "#1B2630", "button": "#202B35",
    "panel": "#141A21", "panel_head": "#141A21", "wrap": "#0B0F14", "border": "#35424E",
    "text": "#E6E6E6", "title": "#F2F2F2", "text2": "#C5CDD4", "muted": "#A5B0BA", "disabled": "#66717C",
    "accent": "#21C6E8", "curve": "#4FA3F7", "ok": "#22c55e", "warn": "#f59e0b", "orange": "#f08c00",
    "err": "#ef4444", "hl": "#2dd4bf",
    "canvas": "#0B0F14", "grid": "#18212A", "node": "#141A21", "node_start": "#1B2630",
    "node_border": "#35424E", "node_text": "#C5CDD4", "port": "#A5B0BA", "edge": "#6F7D8A",
    "plot_bg": "#0B0F14", "plot_fg": "#9AA4AE", "highlight": "#2D6E77", "tooltip": "#141A21",
}
#: 半透明底色的基準色（RGB）與透明度
_TINTS = {"ok": ((64, 192, 87), 0.14, 0.45), "warn": ((250, 176, 5), 0.22, 0.55), "err": ((250, 82, 82), 0.18, 0.5),
          "info": ((34, 139, 230), 0.12, 0.45)}

log = logging.getLogger("labcontrol")


class _Notifier(QtCore.QObject):
    changed = QtCore.pyqtSignal(bool)        # is_dark


notifier: Optional[_Notifier] = None
_mode = "light"
_dark = False
_style_name = "classic"
_solara_mode = "solar"
_cur: Dict[str, str] = {}             # Solara：現在的顏色（鍵跟 LIGHT 一樣）
_tokens: Dict[str, str] = {}          # Solara：labmonitor.style 的 tokens
_watchers: List[Tuple[Any, Callable[[Any], None]]] = []
_applying = False


# ---- 查詢 -----------------------------------------------------------------------
def mode() -> str:
    """經典風格的模式：light | dark | system。"""
    return _mode


def style() -> str:
    """classic | solara。"""
    return _style_name


def current_mode() -> str:
    """目前風格的模式（工具列按鈕顯示的那一種）。"""
    return _solara_mode if _style_name == "solara" else _mode


def is_dark() -> bool:
    return _dark


def colors() -> Dict[str, str]:
    if _style_name == "solara" and _cur:
        return _cur
    return DARK if _dark else LIGHT


def c(name: str) -> str:
    """語意顏色（#rrggbb）。"""
    return colors()[name]


def qc(name: str) -> QtGui.QColor:
    return QtGui.QColor(c(name))


def readable(color: Any) -> QtGui.QColor:
    """深色模式下把太暗的顏色（方塊顏色、迴圈顏色）調亮，讓文字 / 線條看得見；淺色模式原樣回傳。"""
    col = QtGui.QColor(color)
    if _dark:
        h, s_, l, a = col.getHslF()
        if l < 0.62:
            col = QtGui.QColor.fromHslF(max(h, 0.0), min(1.0, s_ * 0.95), 0.62 + (l * 0.1), a)
    return col


def tint(name: str = "info", border: bool = True, radius: int = 6, padding: str = "6px") -> str:
    """半透明提示框 stylesheet（淺色 / 深色都適用）。"""
    (r, g, b), a_bg, a_bd = _TINTS[name]
    s = f"background:rgba({r},{g},{b},{a_bg:.2f});"
    if border:
        s += f" border:1px solid rgba({r},{g},{b},{a_bd:.2f}); border-radius:{radius}px;"
    if padding:
        s += f" padding:{padding};"
    return s


def span(text: str, color: str) -> str:
    """HTML 片段：<span style='color:...'>text</span>，color 可以是語意名稱。"""
    return f"<span style='color:{c(color) if color in LIGHT else color}'>{text}</span>"


# ---- 登記重繪 --------------------------------------------------------------------
def on_change(obj: Any, fn: Callable[[Any], None], call_now: bool = True) -> None:
    """obj 存在時，每次切換外觀呼叫 fn(obj)。"""
    try:
        ref = weakref.ref(obj)
    except TypeError:
        ref = (lambda o=obj: o)          # 不支援 weakref 的物件：一直保留
    _watchers.append((ref, fn))
    if call_now:
        fn(obj)


def _notify() -> None:
    _plot_defaults()
    alive = []
    for ref, fn in list(_watchers):
        o = ref()
        if o is None:
            continue
        try:
            fn(o)
            alive.append((ref, fn))
        except RuntimeError:              # 底層 C++ 物件已刪除
            continue
        except Exception:  # noqa: BLE001 - 一個元件失敗不影響其他
            log.exception("套用外觀失敗：%r", o)
            alive.append((ref, fn))
    _watchers[:] = alive
    if notifier is not None:
        notifier.changed.emit(_dark)


def style_plot(pw: Any, *curves: Tuple[Any, str]) -> Any:
    """pyqtgraph PlotWidget 套用外觀；curves 是 (曲線, 顏色名稱) 讓線色也跟著換。"""
    import pyqtgraph as pg

    def apply(w: Any) -> None:
        w.setBackground(c("plot_bg"))
        pi = w.getPlotItem()
        for ax in ("left", "bottom", "right", "top"):
            a = pi.getAxis(ax)
            a.setPen(pg.mkPen(c("plot_fg")))
            a.setTextPen(pg.mkPen(c("plot_fg")))
        for crv, name in curves:
            try:
                opts = getattr(crv, "opts", {})
                if opts.get("pen") is not None and not (hasattr(opts["pen"], "style") and
                                                        opts["pen"].style() == QtCore.Qt.PenStyle.NoPen):
                    crv.setPen(pg.mkPen(c(name), width=1.5))
                if opts.get("symbol") is not None:
                    crv.setSymbolBrush(c(name))
            except RuntimeError:
                pass

    on_change(pw, apply)
    return pw


def ink(color: str) -> str:
    """1.0.41：狀態文字的顏色（紅 / 橘 / 藍 / 灰）在目前背景上看得清楚（對比 ≥ 4.5 : 1；色相不變）。"""
    from .solara.colors import TEXT_MIN, readable

    return readable(color, [c("window"), c("panel"), c("base")], TEXT_MIN)


def follow_plots(widget: Any, curves: Tuple[Tuple[Any, str], ...] = ()) -> Any:
    """1.0.41：圖表跟著背景（Solara 每個時段、經典亮 / 暗）——底色、座標軸、標題、格線都換。

    widget：PlotWidget 或 GraphicsLayoutWidget（裡面每一張圖都套）。
    curves：(曲線, 固定顏色 "#rrggbb")——顏色保留原本的色相，太淡看不清時自動調深 / 調亮（對比 ≥ 3 : 1）。
    """
    import pyqtgraph as pg

    from .solara.colors import UI_MIN, readable

    def items(w: Any):
        if hasattr(w, "getPlotItem"):
            yield w.getPlotItem()
            return
        ci = getattr(w, "ci", None)
        for it in (getattr(ci, "items", {}) or {}):
            if isinstance(it, pg.PlotItem):
                yield it

    fixed = {id(crv) for crv, _c in curves}
    last = {"fg": None}
    defaults = {"#C8C8C8", "#969696"}            # pyqtgraph 沒指定顏色時的預設線色

    def apply(w: Any) -> None:
        bg, fg = c("plot_bg"), c("plot_fg")
        old = {d.upper() for d in defaults | ({last["fg"]} if last["fg"] else set())}
        last["fg"] = QtGui.QColor(fg).name().upper()
        w.setBackground(bg)
        for pi in items(w):
            for it in list(pi.items):                 # 沒指定顏色的線 / 點外框：跟著座標軸顏色
                if id(it) in fixed or not hasattr(it, "opts"):
                    continue
                try:
                    pen = it.opts.get("pen")
                    if pen is None or isinstance(pen, (list, tuple)) and not pen:
                        continue
                    p = pg.mkPen(pen)
                    if p.style() != QtCore.Qt.PenStyle.NoPen and p.color().name().upper() in old:
                        it.setPen(pg.mkPen(fg, width=p.widthF() or 1))
                except (RuntimeError, AttributeError, TypeError, ValueError):
                    pass
            for ax in ("left", "bottom", "right", "top"):
                a = pi.getAxis(ax)
                a.setPen(pg.mkPen(fg))
                a.setTextPen(pg.mkPen(fg))
            t = pi.titleLabel
            if t is not None and t.text:
                t.setText(t.text, color=fg)
        for crv, color in curves:
            try:
                col = readable(color, [bg], UI_MIN)
                opts = getattr(crv, "opts", {})
                pen = opts.get("pen")
                if pen is not None and not (hasattr(pen, "style") and pen.style() == QtCore.Qt.PenStyle.NoPen):
                    width = pen.widthF() if hasattr(pen, "widthF") else 1.5
                    crv.setPen(pg.mkPen(col, width=width or 1.5))
                if opts.get("symbol") is not None:
                    crv.setSymbolBrush(col)
                    crv.setSymbolPen(col)
            except (RuntimeError, AttributeError):
                pass

    on_change(widget, apply)
    return widget


def _plot_defaults() -> None:
    """之後才建立的圖表（新視窗、setTitle 不帶顏色）預設就用目前的圖表顏色。"""
    try:
        import pyqtgraph as pg

        pg.setConfigOptions(background=c("plot_bg"), foreground=c("plot_fg"))
    except Exception:  # noqa: BLE001
        pass


# ---- 調色盤 -----------------------------------------------------------------------
def palette(dark: bool) -> QtGui.QPalette:
    return _style().palette(dark)


def _style():
    """共用外觀（labmonitor/style.py，Lab Control 與 Monitor 相同）。"""
    import importlib
    import sys
    from pathlib import Path

    root = str(Path(__file__).resolve().parents[3])
    if root not in sys.path:
        sys.path.insert(0, root)
    return importlib.import_module("labmonitor.style")


def _system_is_dark() -> bool:
    try:
        return QtGui.QGuiApplication.styleHints().colorScheme() == QtCore.Qt.ColorScheme.Dark
    except Exception:  # noqa: BLE001 - Qt < 6.5
        return False


def _on_system_changed(*_a: Any) -> None:
    if _style_name == "classic" and _mode == "system" and not _applying:
        apply(mode="system")


def apply(app: Optional[QtWidgets.QApplication] = None, mode: Optional[str] = None,
          style_name: Optional[str] = None) -> bool:
    """套用外觀（不寫檔）。mode / style_name 省略時讀 settings.yaml（app.theme、app.style、app.solara）。
    mode 可以是經典的 light / dark / system，也可以是 Solara 的 daylight / moonlight / solar。回傳是否為深色。"""
    global _mode, _dark, notifier, _applying, _style_name, _solara_mode, _cur, _tokens
    from ...settings import setting

    app = app or QtWidgets.QApplication.instance()
    st = str(style_name or setting("app.style", "classic") or "classic").lower()
    if st not in STYLES:
        log.warning("settings.yaml app.style=%r 不認得，改用 classic", st)
        st = "classic"
    if mode in SOLARA_MODES:
        st = style_name or "solara"
    if st == "solara":
        sm = str(mode if mode in SOLARA_MODES else (setting("app.solara", "solar") or "solar")).lower()
        if sm not in SOLARA_MODES:
            log.warning("settings.yaml app.solara=%r 不認得，改用 solar", sm)
            sm = "solar"
        _solara_mode = sm
        m = str(setting("app.theme", "light") or "light").lower()
    else:
        m = str(mode or setting("app.theme", "light") or "light").lower()
    if m not in MODES:
        log.warning("settings.yaml app.theme=%r 不認得，改用 light", m)
        m = "light"
    first = notifier is None
    if first:
        notifier = _Notifier()
        try:
            QtGui.QGuiApplication.styleHints().colorSchemeChanged.connect(_on_system_changed)
        except Exception:  # noqa: BLE001
            pass
    _applying = True
    try:
        hints = QtGui.QGuiApplication.styleHints()
        _mode = m
        _style_name = st
        if st == "solara":
            from .solara import colors as sol_colors

            eng = _solara_engine()
            if eng.mode != _solara_mode:
                eng.set_mode(_solara_mode, animate=not first)
            pal = eng.target.palette
            # 跟讀檔程式一樣：表面（凹槽、凸起）用「已套用」的顏色畫，跟 stylesheet 永遠一致；光源滑行只改方向與影子
            eng.applied_palette = pal
            _dark = pal.dark
            import time as _t

            _recolor["last"], _recolor["pending"] = _t.monotonic(), None
            _cur = sol_colors.theme_colors(pal, LIGHT, DARK)
            _tokens = sol_colors.style_tokens(pal, _style().LIGHT, _style().DARK)
        else:
            if _engine is not None and _engine.mode != "off":
                _engine.set_mode("off", animate=False)
            if _engine is not None:
                _engine.applied_palette = None
            _cur, _tokens = {}, {}
            if hasattr(hints, "unsetColorScheme") and m == "system":
                hints.unsetColorScheme()
            _dark = _system_is_dark() if m == "system" else (m == "dark")
        if hasattr(hints, "setColorScheme") and (st == "solara" or m != "system"):   # Qt 6.8：Windows 標題列也跟著變
            hints.setColorScheme(QtCore.Qt.ColorScheme.Dark if _dark else QtCore.Qt.ColorScheme.Light)
        if app is not None:
            from .solara import style as solara_style

            if st == "solara":
                solara_style.install(app)          # 按鈕凸起、輸入框凹槽、G3 圓角（只有 Solara）
            else:
                solara_style.uninstall(app)
                if app.style().name().lower() != "fusion":
                    app.setStyle("Fusion")
            app.setPalette(_style().palette(_dark, _tokens or None))
            # 重新套用 stylesheet → 所有 palette(...) 參照重新計算
            app.setStyleSheet(_app_stylesheet())
            _sky(app)
    finally:
        _applying = False
    _notify()
    return _dark


# ---- Solara：光源引擎與天空光層 -------------------------------------------------------------
_engine = None
#: 時刻變換重新上色（全程式的 stylesheet，約 1–2 秒）：跟讀檔程式一樣，至少隔 10 分鐘、等 15 秒沒有操作；
#: 一直在操作的話最晚 45 分鐘也會換。天空光層照常每分鐘慢慢移動（很輕）。
RECOLOR_GAP_S = 600.0
IDLE_S = 15.0
FORCE_S = 45 * 60.0
_recolor = {"last": 0.0, "pending": None, "input": 0.0, "timer": None, "filter": None}


class _InputWatch(QtCore.QObject):
    def eventFilter(self, obj, ev) -> bool:  # noqa: N802
        if ev.type() in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.KeyPress,
                         QtCore.QEvent.Type.Wheel):
            import time as _t

            _recolor["input"] = _t.monotonic()
        return False


def _solara_engine():
    """第一次用到 Solara 才建立：光源移動時重畫天空光層；新的時刻到了排隊重新上色。"""
    global _engine
    if _engine is None:
        from .solara.engine import engine

        _engine = engine()
        _engine.frame.connect(lambda _s: _update_sky())
        _engine.sample.connect(_on_sample)
        app = QtWidgets.QApplication.instance()
        if app is not None:
            _recolor["filter"] = _InputWatch(app)
            app.installEventFilter(_recolor["filter"])
            t = QtCore.QTimer(app)
            t.setInterval(5000)
            t.timeout.connect(_check_recolor)
            _recolor["timer"] = t
    return _engine


def _on_sample(_state) -> None:
    import time as _t

    if _style_name != "solara" or _solara_mode != "solar":
        return
    if _engine is not None and _engine.simulated_hour is not None:     # 測試 / 示範：立刻換
        apply(mode="solar", style_name="solara")
        return
    if _recolor["pending"] is None:
        _recolor["pending"] = _t.monotonic()
    if _recolor["timer"] is not None and not _recolor["timer"].isActive():
        _recolor["timer"].start()


def _check_recolor() -> None:
    import time as _t

    if _recolor["pending"] is None or _style_name != "solara" or _solara_mode != "solar":
        _recolor["pending"] = None
        if _recolor["timer"] is not None:
            _recolor["timer"].stop()
        return
    now = _t.monotonic()
    if now - _recolor["last"] < RECOLOR_GAP_S:
        return
    if now - _recolor["input"] >= IDLE_S or now - _recolor["pending"] >= FORCE_S:
        if _recolor["timer"] is not None:
            _recolor["timer"].stop()
        _swept(lambda: apply(mode="solar", style_name="solara"), True)


def _sky(app: QtWidgets.QApplication) -> None:
    """Solara：每個主視窗（含即時數據、量測監控）加一層天空光；經典：拿掉。"""
    from .solara.skywash import SkyWash, install_skywash

    if _style_name == "solara":
        install_skywash(app)
        for w in app.topLevelWidgets():
            if w.inherits("QMainWindow") and not w.property("solaraNoSky") and \
                    w.findChild(SkyWash, "solaraSkyWash") is None and w.isVisible():
                SkyWash(w)
    _update_sky()


def _update_sky() -> None:
    from .solara.skywash import SkyWash

    app = QtWidgets.QApplication.instance()
    if app is None:
        return
    for w in app.topLevelWidgets():
        sky = w.findChild(SkyWash, "solaraSkyWash")
        if sky is not None:
            sky.setVisible(_style_name == "solara")
            sky.update()


def solara_period() -> str:
    """Solara 現在的時段名稱（晨光、正午、夕陽…）；不是 Solara 時空字串。"""
    if _style_name != "solara" or _engine is None:
        return ""
    from .solara.light import PERIOD_NAMES

    return PERIOD_NAMES.get(_engine.target.period, ("", ""))[0]


def _app_stylesheet() -> str:
    return _style().qss(_dark, _tokens or None, solara=_style_name == "solara")


def _save(key: str, value: str) -> None:
    try:
        from ...core import labfile
        from ...settings import settings

        st = settings()
        st.set(key, value)
        if st.path is not None:
            labfile.set_value(st.path, key, value)
    except Exception as e:  # noqa: BLE001 - 寫檔失敗不影響切換
        log.warning("無法把外觀寫回 settings.yaml（%s）：%s", key, e)


def _swept(fn: Callable[[], bool], involves_solara: bool) -> bool:
    """Solara 換色：舊畫面先蓋在上面，換好之後一道柔光沿光源方向掃過去（約 1.1 秒；系統設定「減少動態效果」時直接換）。"""
    app = QtWidgets.QApplication.instance()
    if not involves_solara or app is None or not any(w.isVisible() for w in app.topLevelWidgets()):
        return fn()
    try:
        from .solara.motion import reduce_motion
        from .solara.transition import begin_sweep, finish_sweep

        eng = _solara_engine()
        target = eng.target
        layers = begin_sweep(target.direction(), target.light, reduce_motion())
    except Exception:  # noqa: BLE001 - 轉場失敗就直接換
        log.debug("Solara 轉場失敗", exc_info=True)
        return fn()
    try:
        return fn()
    finally:
        try:
            finish_sweep(layers)
        except Exception:  # noqa: BLE001
            log.debug("Solara 轉場失敗", exc_info=True)


def set_mode(m: str, save: bool = True) -> bool:
    """切換目前風格的模式並（預設）寫回 settings.yaml：經典 → app.theme，Solara → app.solara。"""
    if m in SOLARA_MODES:
        dark = _swept(lambda: apply(mode=m, style_name="solara"), True)
        if save:
            _save("app.solara", m)
        return dark
    dark = apply(mode=m, style_name="classic") if _style_name == "classic" else apply(mode=m)
    if save:
        _save("app.theme", m)
    return dark


def set_style(st: str, save: bool = True) -> bool:
    """換風格（經典 / Solara），各自記得自己的模式。"""
    if st not in STYLES:
        raise ValueError(st)
    involves = st == "solara" or _style_name == "solara"
    dark = _swept(lambda: apply(style_name=st, mode=_solara_mode if st == "solara" else _mode), involves)
    if save:
        _save("app.style", st)
    return dark


def next_mode() -> str:
    order = CYCLE[_style_name]
    cur = current_mode()
    return order[(order.index(cur) + 1) % len(order)] if cur in order else order[0]


def cycle() -> bool:
    """工具列按鈕：在目前風格的三種模式之間輪流（深色 → 跟隨系統 / 時刻變換 → 淺色 → 深色…）。"""
    return set_mode(next_mode())


def toggle() -> bool:
    """舊名稱（儀器伺服器等視窗也用）：同 cycle()。"""
    return cycle()


def mode_label(m: str) -> str:
    return SOLARA_LABEL.get(m) or MODE_LABEL.get(m, m)


# ---- UI 元件 ----------------------------------------------------------------------
def make_menu(parent: QtWidgets.QWidget, title: str = "外觀") -> QtWidgets.QMenu:
    """「外觀」子選單：介面風格（經典 / Solara）＋這個風格的三種模式（單選，打勾顯示目前設定）。
    風格只能在這裡換；工具列按鈕只在目前風格的模式之間輪流。"""
    menu = QtWidgets.QMenu(title, parent)
    menu.setObjectName("appearanceMenu")

    def fill(_m: Any = None) -> None:
        menu.clear()

        def header(text: str) -> None:            # Fusion 的選單不畫 addSection 的文字：自己放一列灰色小標題
            lab = QtWidgets.QLabel(text)
            lab.setStyleSheet(f"color:{c('muted')}; font-size:11px; font-weight:600; padding:4px 10px 2px 10px;"
                              "background:transparent;")
            wa = QtWidgets.QWidgetAction(menu)
            wa.setDefaultWidget(lab)
            wa.setText(text)
            wa.setEnabled(False)
            menu.addAction(wa)

        header("介面風格")
        g1 = QtGui.QActionGroup(menu)
        for st in STYLES:
            a = menu.addAction(STYLE_LABEL[st])
            a.setCheckable(True)
            a.setChecked(st == _style_name)
            g1.addAction(a)
            a.triggered.connect(lambda _c=False, st=st: set_style(st))
        menu.addSeparator()
        header("顏色" if _style_name == "classic" else "光影")
        g2 = QtGui.QActionGroup(menu)
        order = ("light", "dark", "system") if _style_name == "classic" else ("daylight", "moonlight", "solar")
        for m in order:
            label = mode_label(m)
            if m == "solar" and solara_period():
                label += f"　目前：{solara_period()}"
            a = menu.addAction(label)
            a.setCheckable(True)
            a.setChecked(m == current_mode())
            g2.addAction(a)
            a.triggered.connect(lambda _c=False, m=m: set_mode(m))
    menu.aboutToShow.connect(fill)
    on_change(menu, fill)
    return menu


def make_toggle_action(parent: QtWidgets.QWidget) -> QtGui.QAction:
    """工具列按鈕：顯示**目前**的模式；按一下換下一種（目前風格的三種輪流）。"""
    act = QtGui.QAction(parent)
    act.setObjectName("appearanceCycle")
    act.triggered.connect(lambda: cycle())

    def sync(a: QtGui.QAction) -> None:
        cur = current_mode()
        a.setText(ICON.get(cur, "🌙"))
        now = mode_label(cur)
        if cur == "solar" and solara_period():
            now += f"，現在是{solara_period()}"
        a.setToolTip(f"{STYLE_LABEL[_style_name]}：{now}\n按一下換成 {mode_label(next_mode())}"
                     "\n（換風格：設定 → 外觀）")
    on_change(act, sync)
    return act
