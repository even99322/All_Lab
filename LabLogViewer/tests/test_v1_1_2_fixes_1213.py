"""1.1.2 (2026-12-13): no "new version" notice for the version that is running; EP §5 LR / LA reading."""

from __future__ import annotations


def test_update_notices_for_this_or_an_older_version_are_dropped(tmp_path, monkeypatch):
    from app.core import notifications

    monkeypatch.setattr(notifications, "store_path", lambda: tmp_path / "n.json")
    for version in ("1.1.0", "1.1.1", "1.1.2", "1.1.3"):
        notifications.add("update", {"version": version}, details={"version": version}, key=f"update:{version}")
    notifications.add("measurement", {"name": "scan", "points": 3}, key="m1")
    assert notifications.drop_outdated_updates("1.1.2") == 3
    left = [(r["kind"], r["params"].get("version")) for r in notifications.items()]
    assert ("update", "1.1.3") in left and ("measurement", None) in left
    assert not any(kind == "update" and version in ("1.1.0", "1.1.1", "1.1.2") for kind, version in left)
    assert notifications.drop_outdated_updates("1.1.2") == 0


def test_geometry_reading_says_not_decided_unless_the_comparison_passed():
    from types import SimpleNamespace

    from app.analysis.yig_fitting.cpaep.fit_map import geometry_reading
    from app.analysis.yig_fitting.cpaep.fit_quartic import Check

    ok = Check("模型比較（選定 LA）", "", "", "PASS")
    weak = Check("模型比較（選定 LA）", "", "", "INCONCLUSIVE")
    off = Check("配置判讀：YIG 2 靠近 node 還是 antinode", "", "", "WARN", "比較像 YIG 2 偏離 node 的 LR（CPAEP），不能判定為 RSMEP")
    fine = Check("配置判讀：YIG 2 靠近 node 還是 antinode", "", "", "PASS", "")
    assert geometry_reading(SimpleNamespace(geometry="LA", checks=[ok, fine])) == "LA（RSMEP）"
    assert "無法明確區分" in geometry_reading(SimpleNamespace(geometry="LA", checks=[weak, fine]))
    assert geometry_reading(SimpleNamespace(geometry="LA", checks=[ok, off])).startswith("無法判定：比較像 YIG 2 偏離 node 的 LR")


def test_lr_has_as_many_starting_points_as_la():
    from app.analysis.yig_fitting.cpaep.fit_map import ep_starts

    bg = {"A": 1.0, "phi": 0.0, "tau": 0.0}
    lr, la = ep_starts("LR", 5020.0, 1.0, bg), ep_starts("LA", 5020.0, 1.0, bg)
    assert len(lr) == len(la) == 2
    for start in lr:                                  # both are CPA EPs: 2κ1 = γ1 + γ2 and 2√(κ1κ2) = γ2
        assert abs(2 * start["k1"] - start["g1"] - start["g2"]) < 1e-12
        assert abs(2 * (start["k1"] * start["k2"]) ** 0.5 - start["g2"]) < 1e-12
