"""Part A — Home: folders, the list, the quick preview, tags, de-background, then the result in a Viewer."""

from __future__ import annotations

from pathlib import Path

from app.tutorial import data
from app.tutorial.context import Context
from app.tutorial.tour import Step, _find


def steps(ctx: Context) -> list[Step]:
    """Home (the browser window): folders, the list, the quick preview, tags, de-background → the Viewer."""
    browser, folder = ctx.browser, ctx.folder
    state = ctx.state.setdefault("home", {"viewers": 0, "folder": False, "data": False})
    # only the user's own clicks count (the window selects a folder and a row by itself after a scan)
    ctx.connect(browser.folder_tree.itemClicked,
                lambda item, _c: state.__setitem__("folder", item.text(0) == folder))
    ctx.connect(browser.data_list.itemClicked, lambda *_a: state.__setitem__("data", True))

    def tutorial_folder_item():
        tree = browser.folder_tree
        for i in range(tree.topLevelItemCount()):
            found = _find(tree.topLevelItem(i), folder)
            if found is not None:
                return found
        return None

    def folder_chosen() -> bool:
        return state["folder"] and browser.data_list.topLevelItemCount() > 0

    def choose_folder() -> None:
        item = tutorial_folder_item()
        if item is not None:
            browser.folder_tree.setCurrentItem(item)

    def data_chosen() -> bool:
        return state["data"] and bool(browser.data_list.selectedItems())

    def choose_data() -> None:
        if browser.data_list.topLevelItemCount():
            browser.data_list.setCurrentItem(browser.data_list.topLevelItem(0))

    def folder_target():
        state["folder"] = False
        return browser.folder_tree

    def data_target():
        state["data"] = False
        return browser.data_list

    def remember_viewers() -> bool:
        state["viewers"] = len(ctx.viewers())
        return True

    def viewer_opened() -> bool:
        return ctx.viewer() is not None and len(ctx.viewers()) > state["viewers"]

    # -- tags --
    def selected_tags() -> set:
        _item, entry = browser._selected_data()
        if entry is None or browser.scan_result is None:
            return set()
        return set(browser.tag_store.tags_for(browser._entry_database(entry), entry.relative_path))

    def tag_target():
        state["tags"] = selected_tags()
        return browser.tag_button

    def tagged() -> bool:
        return selected_tags() != state.get("tags", set())

    def search_by_tag() -> None:
        tags = selected_tags() or set(browser.tag_store.list_tags()[:1])
        if tags:
            browser._run_tag_query(tags, "OR")

    # -- de-background --
    def dialog():
        found = getattr(browser, "_debackground_dialog", None)
        try:
            return found if found is not None and found.isVisible() else None
        except RuntimeError:
            return None

    def in_dialog(name: str):
        return lambda: getattr(dialog(), name, None) or browser.debackground_button

    entry_named = ctx.entry_named

    def pick_background() -> None:
        box = dialog()
        if box is None:
            return
        if not box.target_path:
            sweep = entry_named(data.SWEEP)
            if sweep is not None:
                box._set_source("target", sweep.absolute_path)
        background = entry_named(data.BACKGROUND)
        if background is not None:
            box._set_source("background", background.absolute_path)

    def generate() -> None:
        box = dialog()
        if box is not None and box.generate_button.isEnabled():
            box.generate_button.click()

    def result_target():
        remember_viewers()
        return in_dialog("open_viewer_button")()

    def open_result() -> None:
        box = dialog()
        if box is not None:
            box._open_in_viewer()

    dialog_open = lambda: dialog() is not None          # noqa: E731
    background = data.BACKGROUND
    return [
        Step("welcome",
             ("跟著光走", "接下來用一份<b>模擬的教學資料</b>帶你實際操作一輪：看資料、加標籤、用標籤找資料、"
              "去背景，再用 Viewer 打開結果。<br>跟著光走：<b>發光的地方就是下一步要點的</b>。教學結束後，"
              "教學資料會自動刪除，你原本開著的資料夾、標籤與設定都會回來。"),
             ("Follow the light", "Let's go once round with <b>simulated teaching data</b>: looking at data, tagging "
              "it, finding it by tag, removing the background and opening the result in a Viewer.<br>Follow the "
              "light: <b>the glowing spot is what to click next</b>. When the tutorial ends the teaching data is "
              "deleted and the folder, tags and settings you had come back."),
             button="start"),
        Step("folder",
             ("選一個資料夾", f"左邊是<b>資料夾樹</b>：量測檔所在的資料夾。<br>點一下「<b>{folder}</b>」。"),
             ("Pick a folder", "On the left is the <b>folder tree</b>: the folders holding the measurements.<br>"
              f"Click “<b>{folder}</b>”."),
             target=folder_target, done=folder_chosen, skip=choose_folder),
        Step("data",
             ("選一筆量測", "中間列出這個資料夾裡的量測，<b>最新的在上面</b>。<br>點一下任何一筆。"),
             ("Pick a measurement", "The middle lists the measurements in that folder, <b>newest first</b>.<br>"
              "Click any one of them."),
             target=data_target, done=data_chosen, skip=choose_data),
        Step("preview",
             ("快速預覽", "右邊立刻畫出這筆量測，下面是它的<b>註解</b>與<b>量測資訊</b>（掃描、頻率、點數⋯）。"
              "<br>不用打開就能先看一眼。"),
             ("Quick preview", "The right side draws the measurement at once; below it are its <b>comment</b> and "
              "<b>metadata</b> (sweep, frequency, points…).<br>A look without opening it."),
             target=lambda: browser.preview_comment_splitter, button="next"),
        Step("tag",
             ("加上標籤", "<b>標籤</b>（Tag）幫量測分類，之後可以用標籤把資料找回來。<br>"
              "點<b>標籤按鈕</b>，勾一個標籤（或新增一個），按 <b>{ok}</b>。"),
             ("Add a tag", "<b>Tags</b> sort the measurements; later you can find data again by its tags.<br>"
              "Click the <b>tag button</b>, tick a tag (or make a new one) and press <b>{ok}</b>."),
             target=tag_target, done=tagged),
        Step("tags_panel",
             ("這筆量測的標籤", "左下角列出<b>選中量測的標籤</b>。<br>"
              "名字裡有 Flux、Power 等字的量測，程式也會<b>自動</b>加上標籤（規則在 {tags_menu} › {manage_tags}）。"),
             ("Tags of this measurement", "Bottom left lists the <b>tags of the selected measurement</b>.<br>"
              "Measurements named with words such as Flux or Power are tagged <b>automatically</b> too (the rules "
              "are in {tags_menu} › {manage_tags})."),
             target=lambda: browser._tags_group, button="next"),
        Step("retrieve",
             ("用標籤找資料", "點<b>篩選按鈕</b>，選剛才的標籤，按 <b>{ok}</b>：清單只留下有這個標籤的量測。"),
             ("Find data by tag", "Click the <b>filter button</b>, choose the tag you just added and press "
              "<b>{ok}</b>: the list keeps only the measurements with that tag."),
             target=lambda: browser.retrieve_button, done=lambda: browser._active_query is not None,
             skip=search_by_tag),
        Step("back",
             ("回到資料夾", "上方寫著找到幾筆。看完按<b>返回按鈕</b>，清單回到資料夾的全部量測。"),
             ("Back to the folder", "The top says how many were found. Click the <b>back button</b> to see the "
              "whole folder again."),
             target=lambda: browser.clear_query_button, done=lambda: browser._active_query is None,
             skip=browser._clear_query),
        Step("debg_open",
             ("去背景", "量測裡常帶著線材、接頭的<b>起伏與斜率</b>。<b>去背景</b>把它除掉：<br>"
              "回到首頁，點右上方的<b>去背景按鈕</b>。"),
             ("De-background", "Measurements carry the <b>ripple and slope</b> of the cables and connectors. "
              "<b>De-background</b> divides it out:<br>back in the home window, click the <b>de-background "
              "button</b> at the top right."),
             target=lambda: browser.debackground_button, done=dialog_open, skip=browser._open_debackground),
        Step("debg_background",
             ("選背景", "<b>目標</b>是剛才選中的量測（要換可按上面的 {select}）。<br>"
              f"<b>背景</b>是沒放樣品時量到的線：按背景的 <b>{{select}}</b>，選「<b>{background}</b>」。"),
             ("Choose the background", "The <b>target</b> is the measurement you selected ({select} above changes "
              "it).<br>The <b>background</b> is the line measured without the sample: press <b>{select}</b> of the "
              f"background and choose “<b>{background}</b>”."),
             target=in_dialog("background_select_button"),
             done=lambda: bool(dialog() and dialog().background_path and dialog().target_path),
             skip=pick_background, alive=dialog_open, fallback="debg_open"),
        Step("debg_generate",
             ("產生結果", "下面的<b>相容性</b>都打勾後，按 <b>{generate}</b>：<br>"
              "會在同一個資料夾產生 <b>_debg</b> 結尾的新檔，原本的檔案不會被改。"),
             ("Generate", "When every <b>compatibility</b> check is ticked, press <b>{generate}</b>:<br>a new file "
              "ending in <b>_debg</b> is made in the same folder; the original is not changed."),
             target=in_dialog("generate_button"),
             done=lambda: bool(dialog() and dialog()._last_output_path
                               and Path(dialog()._last_output_path).is_file()),
             skip=generate, alive=dialog_open, fallback="debg_open"),
        Step("debg_result",
             ("用 Viewer 打開結果", "按 <b>{open_viewer}</b>：去背景後的量測用 <b>Viewer</b> 打開，"
              "線材的起伏不見了。Viewer 可以細看、換算、擬合、匯出。"),
             ("Open the result in a Viewer", "Press <b>{open_viewer}</b>: the de-backgrounded measurement opens in "
              "a <b>Viewer</b>, the ripple of the line gone. The Viewer is where you look closely, convert, fit and "
              "export."),
             target=result_target, done=viewer_opened, skip=open_result, alive=dialog_open, fallback="debg_open"),
        Step("home_done",
             ("首頁完成！", "你已經會選資料夾、看預覽、加標籤、用標籤找資料、去背景，並用 Viewer 打開結果。"),
             ("Home done!", "You can now pick a folder, preview, tag, find by tag, remove the background and open the "
              "result in a Viewer."),
             button="part_done"),
    ]
