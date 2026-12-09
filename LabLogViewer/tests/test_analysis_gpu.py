"""Settings > Performance > Fitting & 3D drawing method (the analysis process only)."""

import json
import os

import pytest


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def logs(tmp_path, monkeypatch):
    from app.core import analysis_gpu

    folder = tmp_path / "logs"
    folder.mkdir()
    monkeypatch.setattr(analysis_gpu, "_logs", lambda: folder)
    return folder


def test_choices_per_platform_and_environment():
    from app.core.analysis_gpu import choices, effective, environment

    assert choices("darwin") == ("auto", "metal")                 # OpenGL draws no Qt Graphs surface on macOS
    assert choices("win32") == ("auto", "d3d11", "d3d12", "vulkan", "opengl", "software")
    assert "software" not in choices("darwin") and "metal" not in choices("win32")
    assert environment("auto", "darwin") == {}
    assert environment("metal", "darwin") == {"QSG_RHI_BACKEND": "metal"}
    assert environment("opengl", "win32") == {"QSG_RHI_BACKEND": "opengl", "QT_OPENGL": "desktop"}
    assert environment("software", "win32")["QSG_RHI_PREFER_SOFTWARE_RENDERER"] == "1"
    assert effective("d3d12", "darwin") == "auto" and environment("d3d12", "darwin") == {}   # saved on Windows
    assert effective("opengl", "darwin") == "auto" and environment("opengl", "darwin") == {}


def test_store_default_validation_and_save(tmp_path):
    from app.settings.store import SettingsStore

    store = SettingsStore(tmp_path / "settings.json")
    assert store.analysis_gpu() == "auto"
    store.set_analysis_gpu("opengl")
    assert SettingsStore(tmp_path / "settings.json").analysis_gpu() == "opengl"
    with pytest.raises(ValueError):
        store.set_analysis_gpu("cuda")
    payload = json.loads((tmp_path / "settings.json").read_text())
    payload["general"]["analysis_gpu"] = "nonsense"
    (tmp_path / "settings.json").write_text(json.dumps(payload))
    assert SettingsStore(tmp_path / "settings.json").analysis_gpu() == "auto"


def test_process_sets_variables_and_trial_then_recovers(tmp_path, logs, monkeypatch):
    from app.core import analysis_gpu
    from app.settings.store import SettingsStore

    for key in ("QSG_RHI_BACKEND", "LABLOGVIEWER_ANALYSIS_GPU"):
        monkeypatch.delenv(key, raising=False)
    store = SettingsStore(tmp_path / "settings.json")
    choice = analysis_gpu.choices()[1]
    store.set_analysis_gpu(choice)
    monkeypatch.setattr(analysis_gpu, "_alive", lambda pid: False)
    assert analysis_gpu.prepare_process(store) == choice
    assert os.environ["LABLOGVIEWER_ANALYSIS_GPU"] == choice and (logs / analysis_gpu.TRIAL_NAME).is_file()
    for key, value in analysis_gpu.environment(choice).items():
        assert os.environ[key] == value
    # the process died during the trial: the main process goes back to Automatic
    monkeypatch.setattr(analysis_gpu.os, "getpid", lambda: 999999)
    assert analysis_gpu.recover_after_crash(store) is True
    assert store.analysis_gpu() == "auto" and not (logs / analysis_gpu.TRIAL_NAME).exists()
    assert analysis_gpu.recover_after_crash(store) is False


def test_trial_ends_when_a_surface_draws_or_on_normal_exit(tmp_path, logs, monkeypatch):
    from app.core import analysis_gpu
    from app.settings.store import SettingsStore

    store = SettingsStore(tmp_path / "settings.json")
    store.set_analysis_gpu(analysis_gpu.choices()[1])
    analysis_gpu.prepare_process(store)
    monkeypatch.setattr(analysis_gpu, "_device_name", lambda: "Test GPU")
    analysis_gpu.renderer_ok()
    assert not (logs / analysis_gpu.TRIAL_NAME).exists()
    assert analysis_gpu.last_used()["device"] == "Test GPU"
    assert analysis_gpu.recover_after_crash(store) is False and store.analysis_gpu() != "auto"
    analysis_gpu.prepare_process(store)
    analysis_gpu.end_trial()
    assert not (logs / analysis_gpu.TRIAL_NAME).exists()


def test_still_running_process_keeps_its_trial(tmp_path, logs, monkeypatch):
    from app.core import analysis_gpu
    from app.settings.store import SettingsStore

    store = SettingsStore(tmp_path / "settings.json")
    store.set_analysis_gpu(analysis_gpu.choices()[1])
    (logs / analysis_gpu.TRIAL_NAME).write_text(json.dumps({"choice": "x", "pid": 4242}))
    monkeypatch.setattr(analysis_gpu, "_alive", lambda pid: True)
    assert analysis_gpu.recover_after_crash(store) is False and store.analysis_gpu() != "auto"


def test_renderer_ok_does_nothing_in_the_main_process(logs, monkeypatch):
    from app.core import analysis_gpu

    monkeypatch.delenv("LABLOGVIEWER_ANALYSIS_GPU", raising=False)
    monkeypatch.setattr(analysis_gpu, "_confirmed", False)
    analysis_gpu.renderer_ok()
    assert not (logs / analysis_gpu.LAST_NAME).exists()


def test_settings_page_combo(qapp, tmp_path, monkeypatch):
    from app.core import analysis_gpu
    from app.localization import initialize_localization
    from app.settings.dialog import SettingsDialog
    from app.settings.store import SettingsStore

    monkeypatch.setattr(analysis_gpu, "_logs", lambda: tmp_path)
    store = SettingsStore(tmp_path / "settings.json")
    localizer = initialize_localization(qapp, store)
    dialog = SettingsDialog(localizer)
    combo = dialog.analysis_gpu_combo
    assert [combo.itemData(i) for i in range(combo.count())] == list(analysis_gpu.choices())
    assert combo.currentData() == "auto" and "3D" in dialog.analysis_gpu_last.text()
    combo.setCurrentIndex(combo.findData(analysis_gpu.choices()[1]))
    assert store.analysis_gpu() == analysis_gpu.choices()[1]
    localizer.set_language("zh_TW")
    assert dialog.analysis_gpu_label.text() == "擬合與 3D 的繪圖方式"
    assert dialog.analysis_gpu_last.text().startswith("目前使用")
    localizer.set_language("en")
    dialog.close()


def test_automatic_also_records_what_drew(tmp_path, logs, monkeypatch):
    from app.core import analysis_gpu
    from app.settings.store import SettingsStore

    store = SettingsStore(tmp_path / "settings.json")
    assert analysis_gpu.prepare_process(store) == "auto"
    assert not (logs / analysis_gpu.TRIAL_NAME).exists()          # Automatic needs no trial
    monkeypatch.setattr(analysis_gpu, "_device_name", lambda: "Test GPU")
    analysis_gpu.renderer_ok()
    assert analysis_gpu.last_used()["device"] == "Test GPU"       # but "In use" is still filled in
