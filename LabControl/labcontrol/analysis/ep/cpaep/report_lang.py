# 由 LabControl/tools/sync_cpaep.py 從 LabLogViewer/app/analysis/yig_fitting/report_lang.py 複製，請勿直接修改。
"""Report language for the fitting tool's exports (v1.1.0).

Reports, tables, notes, check texts and conclusions are written in Chinese or English. The choice is made
before an analysis runs (the texts of checks and conclusions are produced while fitting) and stays the same
while its report is written. The default follows the program language; either language can be chosen.

    T("中文", "English")                      -> the text in the current report language
    BiDict({"a": ("中文", "English")})       -> a lookup table that answers in the current language
    with report_language("en"): ...          -> run / export in a given language
"""

from __future__ import annotations

from contextlib import contextmanager

LANGUAGES = ("zh", "en")
LANGUAGE_NAMES = {"zh": "中文", "en": "English"}
FOOTER = {"zh": "LabLogViewer 擬合工具", "en": "LabLogViewer fitting tool"}

_language = "zh"
_pairs: dict[str, str] = {}          # every Chinese text T() produced -> its English twin (numbers filled in)
_source: str | None = None           # while exporting a result made in another language: that language


def normalise(language) -> str:
    return "en" if str(language or "").lower().startswith("en") else "zh"


def program_language() -> str:
    """The language the program shows (its default for reports)."""
    try:
        from app.localization import get_localization_manager

        return normalise(get_localization_manager().language)
    except Exception:  # noqa: BLE001 - no localizer (command line): Chinese, as before
        return "zh"


def language() -> str:
    return _language


def set_language(value) -> str:
    global _language
    _language = normalise(value)
    return _language


@contextmanager
def report_language(value):
    global _language
    before = _language
    _language = normalise(value)
    try:
        yield _language
    finally:
        _language = before


def T(zh: str, en: str) -> str:  # noqa: N802 - short on purpose, used in many report texts
    if zh and en and zh != en and len(_pairs) < 200_000:
        _pairs[zh] = en              # remembered so a finished result can be written in the other language
    return en if _language == "en" else zh


def translate(text, to_language: str | None = None) -> str:
    """Rewrite text made in one report language into the other, sentence by sentence (v1.1.0).

    Uses the exact pairs T() produced (with the same numbers), longest first, so a whole sentence is
    replaced before the shorter pieces inside it. Nothing is computed again.
    """
    to_language = normalise(to_language or _language)
    if not isinstance(text, str) or not text:
        return text
    pairs = list(_pairs.items()) if to_language == "en" else [(en, zh) for zh, en in _pairs.items()]
    for source, target in sorted(pairs, key=lambda pair: len(pair[0]), reverse=True):
        if source in text:
            text = text.replace(source, target)
    return text


@contextmanager
def results_made_in(language):
    """While writing a report of a result analysed in ``language``: texts from it are translated by tr()."""
    global _source
    before = _source
    _source = normalise(language)
    try:
        yield
    finally:
        _source = before


def tr(text):
    """Text of a finished result, in the current report language (unchanged when it already is)."""
    if _source is None or _source == _language:
        return text
    return translate(text, _language)


def footer_text() -> str:
    return FOOTER[_language]


def _pick(value):
    if isinstance(value, tuple) and len(value) == 2 and all(isinstance(v, str) for v in value):
        return T(*value)
    if isinstance(value, tuple):
        return tuple(_pick(v) for v in value)
    return value


class BiDict(dict):
    """A dict whose (zh, en) values answer in the current report language."""

    def __getitem__(self, key):
        return _pick(super().__getitem__(key))

    def get(self, key, default=None):
        return _pick(super().get(key, default))

    def items(self):
        return [(key, _pick(value)) for key, value in super().items()]

    def values(self):
        return [_pick(value) for value in super().values()]
