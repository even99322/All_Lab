"""視窗（QtWebEngine，畫面不顯示）：登入後內嵌 Hub 頁面是登入狀態、Hub 導覽列隱藏、選單依權限、
通道斷掉自動換另一條且網頁跟著換主機、量測結束通知、自我檢查。"""
from __future__ import annotations

import time

import pytest

pytest.importorskip("PyQt6.QtWebEngineWidgets")

import PyQt6.QtWebEngineWidgets  # noqa: E402,F401  （要在 QApplication 之前）
from PyQt6.QtCore import QEventLoop, QTimer, QUrl  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from qelapp.channels import FAIL_LIMIT, ChannelManager  # noqa: E402
from qelapp.config import Settings  # noqa: E402
from qelapp.hub import HubError, ping as real_ping  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(["qelapp-tests"])
    yield app


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(cond, timeout=15.0):
    t = time.time()
    while time.time() - t < timeout:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def js(view, code, timeout=10000):
    loop = QEventLoop()
    out = {}
    view.page().runJavaScript(code, lambda r: (out.__setitem__("r", r), loop.quit()))
    QTimer.singleShot(timeout, loop.quit)
    loop.exec()
    return out.get("r")


def loaded(view, path_part, timeout=20.0):
    """網址對了、而且頁面載入完成（document.readyState = complete）。"""
    t = time.time()
    while time.time() - t < timeout:
        QApplication.processEvents()
        if path_part in view.url().toString() and not view.page().isLoading() and \
                js(view, "document.readyState", 2000) == "complete":
            return True
        wait(100)
    return False


def close(w):
    w.shutdown()
    w.deleteLater()
    wait(300)


def make_window(hub, tmp_path, user="admin", pw="adminpw", net=None):
    from qelapp.ui.login import do_login
    from qelapp.ui.main import MainWindow

    chans = [{"key": "lan", "name": "實驗室內網", "url": hub["base"]}, {"key": "vpn", "name": "VPN", "url": hub["base2"]}]
    s = Settings()
    s["channels"] = chans
    up = net if net is not None else {"lan": True, "vpn": True}

    def ping(url, timeout):
        key = "lan" if url == hub["base"] else "vpn"
        if not up.get(key):
            raise HubError(0, "down")
        return real_ping(url, timeout)
    cm = ChannelManager(chans, ping=ping)
    w = MainWindow(s, cm=cm, profile_dir=str(tmp_path / "web"))
    w.tray = None
    w.resize(1200, 800)
    w.show()
    cm.start()
    w.apply_login(do_login(cm.base, user, pw))
    return w, up


def test_pages_logged_in_nav_hidden_and_owner_menu(hub, tmp_path, qapp):
    w, _ = make_window(hub, tmp_path)
    try:
        w.open_section("data")
        v = w.views["data"]
        assert loaded(v, "/data")
        assert until(lambda: js(v, "!!document.querySelector('.qel-nav') && "
                                   "getComputedStyle(document.querySelector('.qel-nav')).display", 2000) == "none", 15)
        r = js(v, "[document.title, getComputedStyle(document.querySelector('.qel-nav')).display, navigator.standalone]")
        assert r[0] == "實驗室數據" and r[1] == "none" and r[2] is True       # 登入狀態（不是登入頁）、導覽列隱藏
        keys = [w.nav.item(i).data(256) for i in range(w.nav.count())]
        assert "console" in keys and "admin" in keys and "papers" in keys
        w.open_section("papers")
        assert loaded(w.views["papers"], hub["paperlib"])
        # 論文庫：Cookie 已經放好，頁面裡呼叫 /api/me 是登入狀態
        st = js(w.views["papers"], "var x=new XMLHttpRequest();x.open('GET','/api/me',false);"
                                   "x.setRequestHeader('X-PL','1');x.send();x.status")
        assert st == 200
        assert "站長" in w.b_user.text() and "實驗室內網" in w.b_chan.text()
        assert "install" not in keys and not w.nav.item(1).icon().isNull()       # 選單有圖示；0.3.0 拿掉「安裝程式」
        assert w.windowTitle().startswith("論文庫")                                 # 標題放在視窗上，不重複一條
        w.toast("測試訊息", 200)
        assert not w.toast_bar.isHidden() and w.toast_text.text() == "測試訊息"
        assert until(lambda: w.toast_bar.isHidden(), 5)
    finally:
        close(w)


def test_theme_follows_dark_and_light(hub, tmp_path, qapp, monkeypatch):
    """0.2.0：側欄、橫幅跟著深色 / 淺色（Hub 網頁也是跟系統），網頁背景同色不會閃白。"""
    from qelapp.ui import theme

    monkeypatch.setenv("QELAPP_THEME", "dark")
    w, _ = make_window(hub, tmp_path)
    try:
        assert w.theme["name"] == "dark" and theme.DARK["side"] in w.side.styleSheet()
        v = w.views[w.current_key]
        assert v.page().backgroundColor().name() == theme.DARK["page"]
        monkeypatch.setenv("QELAPP_THEME", "light")
        w._apply_theme()
        assert w.theme["name"] == "light" and theme.LIGHT["side"] in w.side.styleSheet()
        assert v.page().backgroundColor().name() == theme.LIGHT["page"]
    finally:
        close(w)


def test_member_menu_has_no_owner_items(hub, tmp_path, qapp):
    w, _ = make_window(hub, tmp_path, "alice", "alicepw")
    try:
        keys = [w.nav.item(i).data(256) for i in range(w.nav.count())]
        assert "console" not in keys and "admin" not in keys and "data" in keys
        w.open_section("data")
        assert w.b_ext.isHidden()                       # 0.3.12：Hub 的頁面不用電腦瀏覽器開（站長除外）
        w.open_section("papers")
        assert not w.b_ext.isHidden()
    finally:
        close(w)


def test_channel_failover_reloads_pages_on_other_host(hub, tmp_path, qapp):
    w, up = make_window(hub, tmp_path)
    try:
        w.open_section("notebook")
        v = w.views["notebook"]
        assert loaded(v, "/notebook") and "127.0.0.1" in v.url().host()
        up["lan"] = False
        for _ in range(FAIL_LIMIT):
            ch = w.cm.check()
        assert ch.new == "vpn"
        w._channel_changed(ch)
        assert loaded(v, "localhost") and v.url().path() == "/notebook"
        assert until(lambda: js(v, "document.title") == "實驗記錄", 15)     # 新主機上也是登入狀態
        # 330 回來：顯示「可用，切換」，按下去換回
        up["lan"] = True
        assert w.cm.check() is None and w.cm.better == "lan"
        w._render_status()
        assert not w.b_better.isHidden() and "實驗室內網" in w.b_better.text()
        w._switch_better()
        assert loaded(v, "127.0.0.1") and w.cm.current == "lan" and w.b_better.isHidden()
    finally:
        close(w)


def test_measure_notification_and_page_link_routing(hub, tmp_path, qapp):
    w, _ = make_window(hub, tmp_path)
    got = []
    w.notify = got.append
    try:
        w.watcher.feed({"stations": [{"name": "LAB-1", "run": {"name": "2D", "state": "running"}}]})
        for ev in w.watcher.feed({"stations": [{"name": "LAB-1", "run": {"name": "2D", "state": "finished"}}]}):
            w.notify(ev)
        assert got and got[0]["station"] == "LAB-1"
        # 頁面裡開 Hub 的另一頁 → 換到那個選單項目
        w.open_section("home")
        w.open_url(QUrl(hub["base"] + "/data"))
        assert w.current_key == "data"
        assert w._section_of_url(QUrl(hub["paperlib"] + "/#/p/1")) == "papers"
    finally:
        close(w)


def test_selftest(tmp_path, qapp, capsys):
    from qelapp.selftest import run

    out = tmp_path / "st.txt"
    assert run(str(out)) == 0
    assert "通過" in out.read_text(encoding="utf-8")


def test_switching_pages_loading_bar_repaint_and_crash_reload(hub, tmp_path, qapp):
    """0.2.1：換頁時有載入條、換回已開過的頁面會重畫（尺寸回到原樣）、網頁處理程序當掉自動重新載入。"""
    w, _ = make_window(hub, tmp_path)
    try:
        for key in ("publish", "versions", "publish"):
            w.open_section(key)
            v = w.views[key]
            assert loaded(v, "/")
            assert until(lambda: w.loading.isHidden(), 10)
        wait(200)
        assert w.views["publish"].size() == w.stack.size()                 # 重畫的 1 像素已經還原
        reloaded = []
        w.views["publish"].loadStarted.connect(lambda: reloaded.append(1))
        w._render_died("publish", None, 9)
        assert not w.toast_bar.isHidden() and "重新載入" in w.toast_text.text()
        assert until(lambda: bool(reloaded), 10)
    finally:
        close(w)


def test_desktop_notifications_from_hub(hub, tmp_path, qapp):
    """0.3.1：選單有「通知」；桌面版在 Hub 有自己的訂閱（不用瀏覽器推播），Hub 的通知（模擬結束…）用系統通知顯示。"""
    import json
    import urllib.request

    w, _ = make_window(hub, tmp_path)
    got = []
    w.notify = lambda ev: got.append(ev)
    try:
        assert until(lambda: w.desk_sub is not None)
        w.open_section("notify")
        v = w.views["notify"]
        assert loaded(v, "/notify")
        assert until(lambda: "開著" in (js(v, "document.querySelector('#state').textContent") or ""))
        assert js(v, "window.qelDesktop.device") == w.s["device_id"]
        w._poll_measure()                                          # 第一次：只記下目前的 seq
        assert until(lambda: w.feed_after >= 0)
        body = {"host": "LAB-PC9", "user": "u", "task": "SIM_S", "label": "S 參數模擬", "ok": True, "elapsed": 60}
        req = urllib.request.Request(hub["base"] + "/api/hfss/event", data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5).read()
        assert until(lambda: (w._poll_measure() or True) and wait(300) is None and bool(got), 10)
        assert got[0]["title"] == "✅ S 參數模擬完成" and got[0]["url"] == "/licenses"
        # 「通知」頁關掉這台 → 系統匣的設定跟著關
        js(v, "document.querySelector('#master').click()")
        assert until(lambda: (w._poll_measure() or True) and wait(300) is None and not w.s["notify_measure"], 10)
    finally:
        close(w)


def test_switch_between_remembered_accounts(hub, tmp_path, qapp):
    """0.3.5：記住登入過的帳號，像 Google 帳號一樣一鍵切換（不用再輸入密碼），網頁跟著換人。"""
    from qelapp.ui.login import do_login

    w, _ = make_window(hub, tmp_path)
    try:
        w.store.save(w.login["user"], w.login["token"], w.login.get("paperlib") or {})
        alice = do_login(w.cm.base, "alice", "alicepw")
        w.store.save(alice["user"], alice["token"], alice.get("paperlib") or {})
        w.store.switch("admin")
        w._render_status()
        names = [a.text() for a in w.user_menu.actions()]
        assert any("alice" in n or "小" in n for n in names) and any("新增帳號" in n for n in names)
        w.switch_account("alice")
        assert until(lambda: (w.login.get("user") or {}).get("username") == "alice")
        assert w.store.current() == "alice" and not w._section_visible("console")        # 成員看不到控制台
        w.open_section("home")
        v = w.views["home"]
        assert loaded(v, "/portal")
        me = "var x=new XMLHttpRequest();x.open('GET','/api/platform/me',false);x.send();x.responseText"
        assert '"username": "alice"' in (js(v, me) or "")                                  # 網頁的 cookie 也換成 alice
        w.switch_account("admin")
        assert until(lambda: (w.login.get("user") or {}).get("username") == "admin")
        assert w._section_visible("console")
    finally:
        close(w)


def test_manual_update_check_in_user_menu(hub, tmp_path, qapp, monkeypatch):
    """0.3.7：帳號選單（設定、關於、結束程式那邊）有「檢查更新…」，沒有新版時說明原因。"""
    from PyQt6.QtWidgets import QMessageBox

    from qelapp import update as upd

    w, _ = make_window(hub, tmp_path)
    try:
        names = [a.text() for a in w.user_menu.actions()]
        i = names.index("檢查更新…")
        assert names[i - 1] == "設定…" and names[i + 1].startswith("關於") and "結束程式" in names
        w.t_update.stop()
        wait(3500)                                     # 登入後 3 秒的自動檢查先跑完（不要吃到下面換掉的假結果）
        shown = []
        monkeypatch.setattr(QMessageBox, "information", lambda *a: shown.append(a[2]))
        monkeypatch.setattr(upd, "check_detail", lambda cl, *a: (None, "已經是最新版（這台 0.3.7，Hub 上是 0.3.7）"))
        w.check_update_now()
        assert until(lambda: shown) and "已經是最新版" in shown[0] and not w.b_update.isVisible()
        opened = []
        monkeypatch.setattr(type(w), "_update_dialog", lambda self: opened.append(self.update_info["version"]))
        monkeypatch.setattr(upd, "check_detail", lambda cl, *a: ({"version": "9.9.9", "notes": "", "file": {}}, ""))
        w.check_update_now()
        assert until(lambda: opened) and opened == ["9.9.9"] and "9.9.9" in w.b_update.text()
        monkeypatch.undo()
    finally:
        close(w)


def test_background_results_after_close_are_dropped(hub, tmp_path, qapp, monkeypatch):
    """視窗關掉後才回來的背景結果（檢查更新、通道檢查）與延後重畫，不能再碰已經刪掉的畫面（PyQt 會直接中止程式）。"""
    import sys

    from qelapp import update as upd

    errs = []
    monkeypatch.setattr(sys, "excepthook", lambda t, e, tb: errs.append(e))
    w, _ = make_window(hub, tmp_path)
    w.open_section("publish")
    assert loaded(w.views["publish"], "/")

    def slow(*a):
        time.sleep(0.6)
        return None, "已經是最新版"
    monkeypatch.setattr(upd, "check_detail", slow)
    real = w.cm.check
    monkeypatch.setattr(w.cm, "check", lambda: (time.sleep(0.6), real())[1])
    w.check_update()
    w._check_channels()
    w.open_section("versions")                          # 0 與 30 毫秒後的重畫
    close(w)
    wait(900)
    assert not errs, errs
