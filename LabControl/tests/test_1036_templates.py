"""1.0.36：範本預設步進——2D電流異步每台 0.001 mA、flux 0.1 mA；電腦上 / 專案裡的舊版範本會換成新版。"""
from __future__ import annotations

import pytest

from labcontrol import paths
from labcontrol.scheme.templates import load_template


def test_default_steps():
    a, f = load_template("03_2d_async"), load_template("06_flux")
    assert a.blocks[0].step == pytest.approx(0.001) and a.blocks[0].unit == "mA" and a.template_rev >= 1
    assert f.blocks[0].step == pytest.approx(0.1) and f.blocks[0].unit == "mA" and f.template_rev >= 1


def test_old_lab_copies_are_replaced(tmp_path):
    home = tmp_path / "LAB"
    (home / "templates").mkdir(parents=True)
    old = "scheme: 1\nname: {n}\nblocks:\n- kind: set\n  target: magnet_A\n  mode: sweep\n  start: 0\n  stop: 1\n  step: {s}\n  unit: mA\n"
    (home / "templates" / "03_2d_async.scheme.yaml").write_text(old.format(n="2D電流異步", s=0.01), encoding="utf-8")
    (home / "templates" / "06_flux.scheme.yaml").write_text(old.format(n="flux", s=1), encoding="utf-8")
    paths._upgrade_templates(home)
    for name, step in (("03_2d_async", "step: 0.001"), ("06_flux", "step: 0.1")):
        text = (home / "templates" / f"{name}.scheme.yaml").read_text(encoding="utf-8")
        assert "template_rev: 1" in text and step in text
        assert (home / "templates" / "舊範本_rev0" / f"{name}.scheme.yaml").is_file()
