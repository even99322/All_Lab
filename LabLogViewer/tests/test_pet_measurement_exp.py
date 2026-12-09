"""Pet EXP for measurements Lab Control finished: curve, soft daily cap, once per run, remote split, entry points."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.pet import progress, registry, store  # noqa: E402


@pytest.fixture
def pet_id():
    return registry.PETS[0].id


def _fresh(pet_id):
    return {"current": pet_id, "exp": {}, "levels": {}, "seen": [], "streak": 0, "today": {}}


def test_curve_and_cap_numbers():
    assert round(progress.DAILY_CAP) == 6667
    assert 11000 < progress.SOFT_SCALE < 11500
    got = [round(progress.measurement_exp(m), 1) for m in (1, 10, 30, 60, 180, 720, 5000)]
    assert got[:6] == [10.7, 14.8, 19.7, 23.6, 30.6, 40.0] and got[6] == 40.0      # capped at 12 h
    assert progress.measurement_exp(60, 0.5) == pytest.approx(progress.measurement_exp(60) * 0.5)
    typical = progress.daily_total(progress.TYPICAL_RAW_DAY)
    assert round(progress.TOTAL_EXP / typical) == progress.TYPICAL_DAYS
    assert progress.daily_total(1e9) <= progress.DAILY_CAP                          # ≥ 15 days to Lv.50


def test_once_per_run_and_files_consumed(pet_id):
    st = _fresh(pet_id)
    paid = progress.award_measurement(st, "run-1", 60, paths=["/d/a.nc", "/d/b.nc"])
    assert paid == round(progress.daily_total(progress.measurement_exp(60)))      # soft cap: ~0.59× raw
    assert progress.award_measurement(st, "run-1", 60) == -1                         # same run again
    assert progress.award(st, "measurement", "/d/a.nc") == -1                        # its files: no extra open EXP
    assert st["exp"][pet_id] == paid


def test_remote_split_80_20(pet_id):
    a, b = _fresh(pet_id), _fresh(pet_id)
    pa = progress.award_measurement(a, "r", 720, share=0.8)
    pb = progress.award_measurement(b, "r", 720, share=0.2)
    assert pa == round(progress.daily_total(40 * 0.8)) and pb == round(progress.daily_total(40 * 0.2))
    assert pa == pytest.approx(4 * pb, abs=1)


def test_soft_cap_limits_a_day(pet_id):
    st = _fresh(pet_id)
    total = sum(max(0, progress.award_measurement(st, f"x{i}", 720)) for i in range(3000))
    assert total <= progress.DAILY_CAP + 1
    assert st["today"]["raw"] > progress.DAILY_CAP                                   # raw keeps counting


def test_apply_measurement_and_hook_without_window(pet_id, tmp_path, monkeypatch):
    from app.pet import hooks
    from app.pet.manager import apply_measurement

    monkeypatch.setattr(store, "store_path", lambda: tmp_path / "pet.json")
    assert apply_measurement(_fresh(pet_id), {"minutes": 5}) == -1                   # no run_id
    st = store.load()
    st["current"], st["adopted"] = pet_id, [pet_id]
    store.save(st)
    hooks.measurement_done({"run_id": "r9", "minutes": 30, "fraction": 1, "share": 1}, ["/d/x.nc"])
    hooks.measurement_done({"run_id": "r9", "minutes": 30}, [])                      # duplicate: nothing
    after = store.load()
    assert after["exp"][pet_id] == round(progress.daily_total(progress.measurement_exp(30))) and after["today"]["raw"] > 0


def test_headless_pet_exp_start_writes_and_exits(pet_id, tmp_path):
    """`main.py --pet-exp '<json>'` with no file: records EXP and exits without a window."""
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", HOME=str(tmp_path))
    code = ("import sys; from app.pet import store;"
            f"p=__import__('pathlib').Path({str(tmp_path / 'pet.json')!r});"
            "store.store_path=lambda: p;"
            f"p.write_text(__import__('json').dumps({{'current': {pet_id!r}, 'adopted': [{pet_id!r}]}}));"
            "sys.argv=['main.py','--pet-exp',sys.argv[1]];"
            "import main; rc=main.main(); print('RC', rc)")
    info = json.dumps({"run_id": "h1", "minutes": 60, "fraction": 1, "share": 0.2})
    out = subprocess.run([sys.executable, "-c", code, info], cwd=root, env=env, capture_output=True, text=True,
                         timeout=120)
    assert "RC 0" in out.stdout, out.stderr[-2000:]
    data = json.loads((tmp_path / "pet.json").read_text())
    assert data["exp"][pet_id] == round(progress.daily_total(progress.measurement_exp(60) * 0.2))
