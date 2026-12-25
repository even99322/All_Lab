"""🎓 新手教學：在主視窗上一步一步標出要看的地方（設定 ▾ → 🎓 新手教學，或說明視窗左下）。

* 其他地方變暗，標出來的那一塊可以直接按著試。
* 導覽只切換畫面（頻域 / 時域、S21 / 時域、分頁），不送任何指令給儀器，也不開始量測。
* 兩套：「第一次量測」（主畫面，頻域）、「SHFQC+ 時域量測」。步驟寫在 tour_steps()。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, List, Optional, Sequence

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt, pyqtSignal

from . import theme

MAIN, WAVE = "main", "wave"
TITLES = {MAIN: "第一次量測：認識主畫面", WAVE: "SHFQC+ 時域量測"}
#: 開程式時問一次「第一次使用？」；看過或按「不用了」就不再問
SEEN = "tour_seen"


@dataclass
class Step:
    title: str
    text: str                                                    # 可以用 <b>、<br>
    targets: Sequence[Callable[[Any], Optional[QtWidgets.QWidget]]] = ()   # 依序找，第一個看得到的
    before: Optional[Callable[[Any], None]] = None               # 進這一步之前先切換畫面


def _tool(win: Any, text: str) -> Optional[QtWidgets.QWidget]:
    """工具列上的按鈕。"""
    for tb in win._toolbars:
        for a in tb.actions():
            if a.text() == text:
                return tb.widgetForAction(a)
    return None


def _edit(key: str) -> Callable[[Any], Optional[QtWidgets.QWidget]]:
    return lambda w: w.live.vna.edits.get(key)


def _domain(key: str) -> Callable[[Any], None]:
    return lambda w: w.set_domain(key)


def _mode(mode: str) -> Callable[[Any], None]:
    def go(w: Any) -> None:
        from ...scheme.domain import TIME

        w.set_domain(TIME)
        w.live.vna.set_mode(mode)
    return go


def _where(win: Any) -> str:
    return ("現在是<b>模擬模式</b>，沒有接儀器，可以放心按。" if win.station.simulate else
            "現在接的是<b>實機</b>。想先練習：「設定 ▾ → 🧪 模擬模式」打勾再重新開啟，畫面一樣、資料是假的。")


def tour_steps(win: Any, which: str) -> List[Step]:
    from ...scheme.domain import FREQ
    from .live.vna_panel import S21
    from .live.vna_panel import WAVE as TIME_MODE

    connect = lambda w: w.b_connect_all  # noqa: E731
    params = lambda w: w.param_panel  # noqa: E731
    plot = lambda w: w.plot_panel  # noqa: E731
    if which == MAIN:
        return [
            Step("歡迎", "大約 3 分鐘，帶你看過主畫面，知道第一次量測要按哪裡。<br><br>導覽只切換畫面，"
                 "<b>不會改儀器設定，也不會開始量測</b>。亮起來的地方可以直接按著試。<br><br>" + _where(win),
                 before=_domain(FREQ)),
            Step("頻域 / 時域", "整個畫面有兩套：<b>頻域</b>用 VNA 掃頻，<b>時域</b>用 SHFQC+ 量 S21 和脈衝波形。"
                 "<br>兩邊各記各的方案，切過去再切回來不會不見。", [lambda w: w.domain_switch]),
            Step("1　連線儀器", "按「<b>全部連線</b>」。連線只讀狀態，不會開輸出。<br>要一台一台連、新增儀器或看錯誤訊息，"
                 "用工具列最左邊的「🖧 儀器伺服器」（視窗窄時在「視窗 ▾」裡）。", [connect]),
            Step("2　看即時圖", "連上 VNA 就一直讀，RF 開或關都讀。<br>• 上面那排按鈕換格式（dB Mag、Phase…）<br>"
                 "• 雙擊加 marker，拖座標軸縮放<br>• 「＋ Trace」加一條，拖曲線名稱到圖中間 = 疊在一起", [plot]),
            Step("3　儀器現在的設定", "改了數字，框會變橘色，按「<b>套用設定</b>」才寫進儀器。<br>"
                 "滑鼠滾輪動的是游標左邊那一位數。常用的一組設定可以「＋ 存成常用」。<br><br>"
                 "調好要拿來量測：流程圖上方會出現黃色提示，按「<b>帶進方案</b>」。", [params]),
            Step("4　電磁鐵", "填目標電流按「▶ 前往」，會依速率慢慢升，不會跳。「■ 停止」= 停在現在的值。<br>"
                 "⏻ 關閉時先降到 0 再關輸出，下次開啟會問要不要升回來。", [lambda w: w.dc_panel]),
            Step("5　量測流程圖", "從「開始」往下執行。藍色是<b>掃描</b>（例如電流），橘色是<b>量測</b>（SHFQC+ 是紫色），綠色是<b>存檔</b>。<br>"
                 "• <b>雙擊</b>節點改範圍和設定<br>• 工具列「範本 ▾」有現成的 2D 掃描等流程", [lambda w: w.flow.view]),
            Step("6　這次量測要用的設定", "這裡是<b>量測時</b>會套用、並寫進檔案的設定，可以直接改。<br><br>"
                 "跟右下的「參數設置」不同：那邊是儀器<b>現在</b>的值，按開始量測後會改成這裡的值。<br>"
                 "起點、終點旁的「<b>⤓</b>」：填進電磁鐵目前的電流。",
                 [lambda w: w.flow.record]),
            Step("7　檔名與檢查", "填檔名、選專案；下面綠色框是實際會存到哪裡。<br>"
                 "看到紅色的「✖ 1 個錯誤」就點它，會跳到「檢查與估時」並選到有問題的方塊。", [lambda w: w.files],
                 before=lambda w: w.files.setCurrentIndex(0)),
            Step("8　開始量測", "按「<b>▶ 開始量測</b>」（F5）。「量測監控」視窗會跳出來，看進度、曲線與 2D 影像。<br>"
                 "提早結束按監控右上角的「⏹ 結束量測」，量到的點照樣存檔。<br>"
                 "量完上面會列出檔名，旁邊就是「用讀檔程式開啟」「整批分析…」「打開資料夾」。", [lambda w: w.run_btn]),
            Step("完成", "隨時按 <b>F1</b> 看完整說明（可以搜尋，也可以複製整章貼給自己的 AI 問）。<br><br>"
                 "要用 SHFQC+ 量脈衝與衰減，接著看另一套教學：「設定 ▾ → 🎓 新手教學 → SHFQC+ 時域量測」。"),
        ]
    return [
        Step("SHFQC+ 時域量測", "目標：送一個脈衝進樣品，看收到的波形，量出共振腔的壽命，再存成檔案。大約 4 分鐘。<br><br>"
             "接線：<b>QA 通道 Output → 樣品 → QA 通道 Input</b>。第一次先直接對接（中間加衰減器），平坦段應該接近 0 dB。"
             "<br><br>導覽只切換畫面，不會改儀器設定。" + _where(win), before=_mode(S21)),
        Step("1　連線", "按「<b>全部連線</b>」。SHFQC+ 要先在電腦上開著 LabOne 的 Data Server，"
             "<code>instruments.yaml</code> 的 <code>device:</code> 填背板序號。", [connect]),
        Step("2　先用 S21 找共振", "圖的右上角停在「<b>S21</b>」：跟 VNA 一樣掃頻。先找到共振的谷，下一步要用它的頻率。"
             "<br>沒看到谷就把右下的「頻寬(span)」加大，按「套用設定」。", [plot], before=_mode(S21)),
        Step("3　把中心頻率設在共振上", "按「<b>⌖ 最低點置中</b>」，中心頻率就換成谷底。<br>"
             "脈衝會用這個中心頻率當載波，所以要先設好，再切到時域。", [lambda w: w.live.vna.b_center, params], before=_mode(S21)),
        Step("4　切到時域", "右上角按「<b>時域</b>」，橫軸變成時間：<br>• 訊號大約晚 0.2 µs 才出現（儀器內部與線路）<br>"
             "• 中間的<b>平坦段</b> = 這個頻率的 S21<br>• 脈衝結束後的<b>尾巴</b> = 共振腔把能量放出來",
             [plot], before=_mode(TIME_MODE)),
        Step("5　編輯送出的脈衝", "按「<b>編輯波形…</b>」：用表格一段一段接（方波、高斯、平頂高斯、公式、匯入 CSV），"
             "右邊馬上畫出波形和頻譜。<br><br>最多 <b>4096 點 = 2.048 µs</b>（0.5 ns 一點），超過不能套用。"
             "長度寫 <b>L</b> 就是用下面的「脈衝長度」，可以在流程圖裡掃描。", [_edit("waveform"), params],
             before=_mode(TIME_MODE)),
        Step("6　記錄多久、平均幾次", "• <b>記錄長度</b>：比脈衝長，才看得到衰減<br>"
             "• <b>時間解析度</b>：幾 ns 平均成一點，要比衰減快很多<br>• <b>波形平均</b>：越多雜訊越小<br>"
             "• <b>重複週期</b>：至少 5 倍壽命，讓樣品完全回復<br><br>改完按「套用設定」。",
             [lambda w: w.live.vna.form_box, params], before=_mode(TIME_MODE)),
        Step("7　換分析方式", "圖上面那排按鈕：<br>• <b>振幅、I、Q</b>：波形本身<br>• <b>功率 dB</b>：指數衰減變成直線<br>"
             "• <b>IQ 平面</b>：在複數平面上怎麼走<br>• <b>FFT、瞬時頻率</b>：訊號離載波多遠<br>"
             "• <b>累積積分</b>：積分到多久就夠了<br><br>按「＋ Trace」可以同時看好幾種。",
             [plot], before=_mode(TIME_MODE)),
        Step("8　量壽命", "圖的右上方按「<b>τ 衰減擬合</b>」：自動抓脈衝結束後那一段，顯示 τ、光子壽命、κ/2π、Q，"
             "以及共振離載波多遠。尾巴有兩個模態時，也會給各自的 τ 和分裂。<br>範圍抓得不好，拖圖上淺色區域的邊自己選。"
             "<br><br>旁邊的「<b>參考 ▾</b>」：磁場移開時記一條，圖上就只剩 YIG 的部分。"
             "「<b>脈衝判讀</b>」：送高斯脈衝，看兩個零點重合了沒有。", [plot],
             before=_mode(TIME_MODE)),
        Step("9　看到「過載」就先降功率", "收到的訊號超過「輸入範圍」時，這裡會出現紅字「⚠ 輸入過載」。"
             "波形會失真，也<b>可能損壞儀器</b>：馬上把功率調低，或把輸入範圍調高。",
             [lambda w: w.live.vna.rf_state, plot], before=_mode(TIME_MODE)),
        Step("10　存成檔案", "即時圖只是看，要存檔得放進流程圖：<b>雙擊紫色的 SHFQC 方塊</b>，"
             "「量測通道」勾 <b>WAVE</b>，設定波形與平均。<br><br>外面接一個掃描，就能掃電流、功率、中心頻率或脈衝長度，"
             "每一點存一條波形。", [lambda w: w.flow.view], before=_mode(TIME_MODE)),
        Step("11　開始", "檢查左下的檔名，按「<b>▶ 開始量測</b>」。量測中即時圖會暫停，量完自動恢復。", [lambda w: w.run_btn]),
        Step("完成", "細節與常見問題在 <b>F1 → SHFQC+ 時域：新手教學</b>（也講頻率梳、SG 同步脈衝、跟別的儀器同步）。<br><br>"
             "量完要看 τ、零點、分裂隨電流或功率怎麼變：「工具 ▾ → 📊 整批分析」。<br><br>"
             "可以先在模擬模式把這幾步走一次，再到實機上做。"),
    ]


class _Shade(QtWidgets.QWidget):
    """整個主視窗變暗，挖一個洞；洞裡的東西照樣可以按（用 mask，洞不收滑鼠）。"""

    def __init__(self, win: QtWidgets.QWidget) -> None:
        super().__init__(win)
        self.setObjectName("tourShade")
        self.hole = QtCore.QRect()

    def set_hole(self, r: QtCore.QRect) -> None:
        self.hole = r
        region = QtGui.QRegion(self.rect())
        if not r.isEmpty():
            region = region.subtracted(QtGui.QRegion(r))
        self.setMask(region)
        self.update()

    def paintEvent(self, _ev) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 120 if not self.hole.isEmpty() else 90))
        if not self.hole.isEmpty():
            p.setPen(QtGui.QPen(theme.qc("accent"), 3))
            p.drawRect(self.hole.adjusted(-2, -2, 1, 1))


class Tour(QtCore.QObject):
    finished = pyqtSignal()

    def __init__(self, win: Any, which: str = MAIN) -> None:
        super().__init__(win)
        self.win, self.which = win, which
        self.steps = tour_steps(win, which)
        self.index = -1
        self.shade = _Shade(win)
        self.card = QtWidgets.QFrame(win)
        self.card.setObjectName("tourCard")
        self.card.setFixedWidth(380)
        v = QtWidgets.QVBoxLayout(self.card)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(8)
        self.title, self.text, self.note = QtWidgets.QLabel(), QtWidgets.QLabel(), QtWidgets.QLabel()
        self.title.setObjectName("tourTitle")
        for lab in (self.text, self.note):
            lab.setWordWrap(True)
            lab.setTextFormat(Qt.TextFormat.RichText)
        for lab in (self.title, self.text, self.note):
            v.addWidget(lab)
        h = QtWidgets.QHBoxLayout()
        self.count = QtWidgets.QLabel()
        self.b_quit = QtWidgets.QPushButton("結束教學")
        self.b_back = QtWidgets.QPushButton("上一步")
        self.b_next = QtWidgets.QPushButton("下一步")
        self.b_next.setProperty("primary", True)
        self.b_quit.clicked.connect(self.stop)
        self.b_back.clicked.connect(lambda: self.go(self.index - 1))
        self.b_next.clicked.connect(lambda: self.go(self.index + 1))
        h.addWidget(self.count)
        h.addStretch(1)
        for b in (self.b_quit, self.b_back, self.b_next):
            h.addWidget(b)
        v.addLayout(h)
        esc = QtGui.QShortcut(QtGui.QKeySequence("Esc"), self.card)
        esc.setContext(Qt.ShortcutContext.WindowShortcut)
        esc.activated.connect(self.stop)
        theme.on_change(self.card, lambda _c: self._style())
        self._timer = QtCore.QTimer(self)                    # 標的會動（連上儀器後才出現、分隔線被拖）：一直跟著
        self._timer.setInterval(200)
        self._timer.timeout.connect(self.place)
        win.installEventFilter(self)

    def _style(self) -> None:
        self.card.setStyleSheet(f"#tourCard {{ background:{theme.c('panel')}; border:1px solid {theme.c('accent')};"
                                " border-radius:10px; }"
                                f"#tourTitle {{ font-size:15px; font-weight:700; color:{theme.c('title')}; }}")
        self.note.setStyleSheet(f"color:{theme.c('warn')};")
        self.count.setStyleSheet(f"color:{theme.c('muted')};")

    def start(self) -> "Tour":
        self.go(0)
        self._timer.start()
        return self

    @property
    def step(self) -> Step:
        return self.steps[self.index]

    def go(self, i: int) -> None:
        if i >= len(self.steps):
            self.stop()
            return
        self.index = max(0, i)
        s = self.step
        if s.before is not None:
            s.before(self.win)
        self.title.setText(s.title)
        self.text.setText(s.text)
        self.count.setText(f"{self.index + 1} / {len(self.steps)}")
        self.b_back.setEnabled(self.index > 0)
        self.b_next.setText("完成" if self.index == len(self.steps) - 1 else "下一步")
        self.place()
        self.b_next.setFocus()

    def target(self) -> Optional[QtWidgets.QWidget]:
        """這一步要標的東西：第一個看得到、而且在主視窗裡的。"""
        for find in self.step.targets:
            w = find(self.win)
            try:
                if w is not None and w.isVisible() and w.window() is self.win and w.width() > 0:
                    return w
            except RuntimeError:                              # 剛好被重建
                continue
        return None

    def place(self) -> None:
        if self.index < 0:
            return
        win = self.win.rect()
        self.shade.setGeometry(win)
        w = self.target()
        hole = QtCore.QRect()
        if w is not None:
            hole = QtCore.QRect(w.mapTo(self.win, QtCore.QPoint(0, 0)), w.size()).adjusted(-5, -5, 5, 5)
            p = w.parentWidget()
            while p is not None and p is not self.win:        # 在捲動區裡只露出一部分
                hole = hole.intersected(QtCore.QRect(p.mapTo(self.win, QtCore.QPoint(0, 0)), p.size()).adjusted(-5, -5, 5, 5))
                p = p.parentWidget()
            hole = hole.intersected(win.adjusted(3, 3, -3, -3))
        first = self.step.targets and not self._is(self.step.targets[0], w)
        self.note.setText("（要標的地方還沒出現：先連上儀器，或關掉獨立的「即時數據」視窗。）" if first else "")
        self.note.setVisible(bool(first))
        if hole != self.shade.hole or not self.shade.isVisible():
            self.shade.set_hole(hole)
        self.shade.show()
        self.shade.raise_()
        self.card.layout().activate()
        self.card.setFixedHeight(self.card.layout().totalHeightForWidth(self.card.width()))
        self.card.move(self._spot(hole, win))
        self.card.show()
        self.card.raise_()

    def _is(self, find: Callable, w: Any) -> bool:
        return w is not None and find(self.win) is w

    def _spot(self, hole: QtCore.QRect, win: QtCore.QRect) -> QtCore.QPoint:
        """說明卡放在洞的旁邊放得下的地方；都放不下（標的很大）→ 蓋在洞裡的角落。"""
        w, h, gap = self.card.width(), self.card.height(), 14
        if hole.isEmpty():
            return QtCore.QPoint((win.width() - w) // 2, (win.height() - h) // 2)
        y = min(max(hole.top(), 8), win.height() - h - 8)
        x = min(max(hole.left(), 8), win.width() - w - 8)
        for px, py in ((hole.left() - w - gap, y), (hole.right() + gap, y), (x, hole.bottom() + gap), (x, hole.top() - h - gap)):
            if 8 <= px <= win.width() - w - 8 and 8 <= py <= win.height() - h - 8:
                return QtCore.QPoint(px, py)
        return QtCore.QPoint(min(hole.right() - w - gap, win.width() - w - 8), min(hole.bottom() - h - gap, win.height() - h - 8))

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802
        if obj is self.win and ev.type() == QtCore.QEvent.Type.Resize:
            QtCore.QTimer.singleShot(0, self.place)
        return False

    def stop(self) -> None:
        if self.index < 0:
            return
        self.index = -1
        self._timer.stop()
        self.win.removeEventFilter(self)
        for w in (self.shade, self.card):
            w.hide()
            w.deleteLater()
        self.finished.emit()


class Offer(QtWidgets.QFrame):
    """第一次開程式：右下角問要不要看教學（不擋畫面）。"""

    def __init__(self, win: Any, start: Callable[[], None], dismiss: Callable[[], None]) -> None:
        super().__init__(win)
        self.setObjectName("tourOffer")
        h = QtWidgets.QHBoxLayout(self)
        h.setContentsMargins(14, 10, 10, 10)
        h.addWidget(QtWidgets.QLabel("🎓 第一次用 Lab Control？3 分鐘帶你走一遍。"))
        self.b_yes, self.b_no = QtWidgets.QPushButton("看教學"), QtWidgets.QPushButton("不用了")
        self.b_yes.setProperty("primary", True)
        self.b_no.setToolTip("之後在「設定 ▾ → 🎓 新手教學」還找得到")
        for b, fn in ((self.b_yes, start), (self.b_no, dismiss)):
            b.clicked.connect(lambda _c, fn=fn: (self.hide(), self.deleteLater(), fn()))
            h.addWidget(b)
        theme.on_change(self, lambda w: w.setStyleSheet(
            f"#tourOffer {{ background:{theme.c('panel')}; border:1px solid {theme.c('accent')}; border-radius:10px; }}"))
        self.adjustSize()
        self.move(win.width() - self.width() - 16, win.height() - self.height() - 44)
        self.show()
        self.raise_()
