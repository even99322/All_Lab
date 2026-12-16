"""Hub 1.0.63：數據索引把每個檔交給另一個解析程序做，解析程序被砍掉時容器不重開、不會一直重新開始。"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.test_104 import _share, llvcore, nc_files  # noqa: F401 — pytest fixtures

ROOT = Path(__file__).resolve().parents[1]


def _rows(ix):
    return {r["rel"]: dict(r) for r in ix.con.execute("SELECT * FROM files")}


def test_worker_parses_and_comes_back_after_it_is_killed(tmp_path, nc_files, llvcore):  # noqa: F811
    from labhub import indexer

    share, data = _share(tmp_path, nc_files), tmp_path / "data"
    w = indexer.Worker(data)
    rel = f"proj/Data_1014/{nc_files[0].name}"
    try:
        row = w.parse(share, rel, 2 << 30)
        assert row["status"] == "ok" and row["preview"] == "ok"
        w.proc.kill()                                   # 像 NAS 記憶體不夠時被系統砍掉
        w.proc.wait()
        row = w.parse(share, rel, 2 << 30)              # 下一個檔：自己開一個新的
        assert row["status"] == "ok"
    finally:
        w.close()


def test_a_file_that_kills_the_worker_is_retried_once_then_marked(tmp_path, nc_files, llvcore, monkeypatch):  # noqa: F811
    from labhub import indexer

    share, data = _share(tmp_path, nc_files), tmp_path / "data"
    bad = f"proj/Data_1014/{nc_files[0].name}"
    real = indexer.Worker.parse

    def parse(self, root, rel, preview_max):
        if rel == bad:
            raise indexer.WorkerDied("exit -9")
        return real(self, root, rel, preview_max)

    monkeypatch.setattr(indexer.Worker, "parse", parse)
    ix = indexer.Indexer(share, data)
    try:
        r = ix.pass_once()
        assert r["finished"] and r["indexed"] == 1 and r["retry"] == 1        # 第一次：先跳過，另一個照做
        assert bad not in _rows(ix) and not indexer.get_meta(ix.con)["complete"]
        assert indexer.get_meta(ix.con)["current"] is None                   # 主程式沒停：不會被當成「中斷」
        r = ix.pass_once()                                                    # 第二次：記為錯誤，不再試
        row = _rows(ix)[bad]
        assert r["indexed"] == 1 and row["status"] == "error" and row["error"] == indexer.WORKER_ERROR
        assert ix.pass_once()["indexed"] == 0
    finally:
        ix.worker.close()


def test_stopping_while_a_file_is_parsed_does_not_mark_it(tmp_path, nc_files, llvcore, monkeypatch):  # noqa: F811
    from labhub import indexer

    share, data = _share(tmp_path, nc_files), tmp_path / "data"
    ix = indexer.Indexer(share, data)

    def parse(self, root, rel, preview_max):
        ix.stop = True                                  # Hub 更新時容器收到 SIGTERM
        raise indexer.WorkerDied("stop")

    monkeypatch.setattr(indexer.Worker, "parse", parse)
    r = ix.pass_once()
    assert not r["finished"] and not _rows(ix) and indexer.get_meta(ix.con)["current"] is None
    monkeypatch.undo()
    ix2 = indexer.Indexer(share, data)                  # 重新啟動：兩個檔都還會做，沒有記成錯誤
    try:
        assert ix2.pass_once()["indexed"] == 2
        assert {r["status"] for r in _rows(ix2).values()} == {"ok"}
    finally:
        ix2.worker.close()


def test_files_marked_by_the_old_restart_loop_are_parsed_again_once(tmp_path, nc_files, llvcore):  # noqa: F811
    from labhub import indexer

    share, data = _share(tmp_path, nc_files), tmp_path / "data"
    ix = indexer.Indexer(share, data)
    try:
        ix.pass_once()
    finally:
        ix.worker.close()
    rel = f"proj/Data_1014/{nc_files[0].name}"
    ix.con.execute("UPDATE files SET status = 'error', error = ?, preview = 'none: indexer stopped' WHERE rel = ?",
                   (indexer.STOPPED_ERROR, rel))
    indexer.set_meta(ix.con, worker_retry=None)         # 像 1.0.62 以前留下來的
    ix.con.commit()
    ix2 = indexer.Indexer(share, data)
    try:
        assert ix2.pass_once()["indexed"] == 1 and _rows(ix2)[rel]["status"] == "ok"
        ix2.con.execute("UPDATE files SET status = 'error', error = ? WHERE rel = ?", (indexer.STOPPED_ERROR, rel))
        ix2.con.commit()
    finally:
        ix2.worker.close()
    ix3 = indexer.Indexer(share, data)                  # 只做一次：之後照舊跳過
    try:
        assert ix3.pass_once()["indexed"] == 0
    finally:
        ix3.worker.close()


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="NAS 是 Linux")
def test_worker_memory_limit_gives_memory_error_not_a_dead_nas():
    code = ("import labhub.indexer as m; m._limit_memory(64)\n"
            "try:\n    b = bytearray(400 << 20)\n    print('allocated')\n"
            "except MemoryError:\n    print('memory error')\n")
    out = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "memory error", out.stderr


def test_stop_flag_ends_a_slow_parse_quickly(tmp_path):
    from labhub import indexer

    w = indexer.Worker(tmp_path)
    w.proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True)
    flag = {"stop": False}
    w.stop = lambda: flag["stop"]
    t0 = time.time()
    flag["stop"] = True
    with pytest.raises(indexer.WorkerDied):
        w._read(30)
    assert time.time() - t0 < 5 and w.proc is None
