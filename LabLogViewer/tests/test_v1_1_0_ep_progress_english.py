"""v1.1.0: in the English interface the EP analysis status line has no Chinese while it runs
(bug 2026-12-08: "Trace 277（1/2）· 窗口 3/4：k = 2 …" was shown untranslated)."""

from app.analysis.yig_fitting.cpaep import validate as V
from app.analysis.yig_fitting.cpaep.config import CPAEPConfig
from app.analysis.yig_fitting.cpaep.pipeline import run_trace_selection
from app.analysis.yig_fitting.cpaep.preprocess import Dataset
from app.analysis.yig_fitting.report_lang import report_language
from app.localization.zh_source import has_chinese, zh_to_en


def test_every_progress_message_of_a_full_run_has_english():
    f, current, s = V.synthetic_map("LR")
    dataset = Dataset(f * 1e6, s, True, current, "I", "mA", "S21", "synthetic")
    cfg = CPAEPConfig(bootstrap=10, multistart=2, map_bootstrap=2, profile_n_grid=(2.0, 6.0, 0.5))
    seen = set()
    with report_language("zh"):                         # a Chinese report language is the hardest case
        run_trace_selection(dataset, cfg, normalisation="already", entries=(30, 31),
                            sections=("quartic", "merging", "map"),
                            progress=lambda message, _fraction: message and seen.add(message))
    assert len(seen) > 15
    assert [m for m in seen if has_chinese(zh_to_en(m))] == []
