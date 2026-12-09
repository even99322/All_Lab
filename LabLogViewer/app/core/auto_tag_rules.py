"""Automatic Tag rules (v1.0.11): "when this keyword is seen, add these Tags".

Each rule has
  keywords        one or more (any of them matches)
  fields          where to look: file name, log name, path (folders + file), comment
  mode            contains / whole word / regular expression
  case_sensitive  off by default
  tags            the Tags it adds
The three built-in rules (Flux, BG, De-background) are rules too and can be edited, switched off or reset.
While a built-in rule is left as shipped it matches exactly as before v1.0.11 (its original patterns).

Whole word: the keyword is not glued to a letter or digit on either side; "_", "-", ".", spaces and the
ends of the text separate words (so "0828_CPAEP_2.hdf5" contains the word CPAEP).

Rules are applied by TagStore.initialize_entries like the built-in defaults always were: a file whose
Tags the user set by hand keeps them (rules do not override a user's decision).
"""

from __future__ import annotations

import re
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

FIELDS = ("file", "log", "path", "comment")
MODES = ("contains", "word", "regex")

# the patterns the built-in defaults have always used (kept for unedited built-in rules)
_FLUX_RE = re.compile(r"(?:^|[\s_-])Flux-dep(?:$|[\s_.-])", re.IGNORECASE)
_BG_RE = re.compile(r"(?:^|[\s_.-])BG(?:$|[\s_.-])", re.IGNORECASE)
_DEBG_RE = re.compile(r"(?:_debg|(?:^|[\s_.-])(?:debg|de[-_ ]?background)(?:$|[\s_.-]))", re.IGNORECASE)


@dataclass
class AutoTagRule:
    keywords: list[str]
    tags: list[str]
    fields: list[str] = field(default_factory=lambda: ["file", "log"])
    mode: str = "word"
    case_sensitive: bool = False
    enabled: bool = True
    builtin: str = ""                 # "flux" / "bg" / "debg" for the built-in rules
    edited: bool = False              # a built-in rule changed by the user (matches like any rule then)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict) -> "AutoTagRule | None":
        if not isinstance(value, dict):
            return None
        keywords = [str(k).strip() for k in value.get("keywords", []) if str(k).strip()]
        tags = [str(t).strip() for t in value.get("tags", []) if str(t).strip()]
        fields = [f for f in value.get("fields", []) if f in FIELDS]
        mode = value.get("mode") if value.get("mode") in MODES else "word"
        rule = cls(keywords=keywords, tags=tags, fields=fields or ["file", "log"], mode=mode,
                   case_sensitive=bool(value.get("case_sensitive", False)),
                   enabled=bool(value.get("enabled", True)),
                   builtin=str(value.get("builtin", "")) if value.get("builtin") in BUILTIN_IDS else "",
                   edited=bool(value.get("edited", False)))
        if isinstance(value.get("id"), str) and value["id"]:
            rule.id = value["id"]
        return rule

    def problem(self) -> str:
        """Why this rule cannot be used ('' when it can)."""
        if not self.keywords:
            return "Enter a keyword."
        if not self.tags:
            return "Choose the Tags to add."
        if not self.fields:
            return "Choose where to look."
        if self.mode == "regex":
            for keyword in self.keywords:
                try:
                    re.compile(keyword)
                except re.error as error:
                    return f"Not a valid regular expression: {keyword} ({error})"
        return ""


def builtin_rules() -> list[AutoTagRule]:
    """The shipped defaults, shown as rules (their unedited matching is the original one)."""
    where = ["file", "log", "path"]
    return [
        AutoTagRule(["Flux-dep"], ["Flux"], list(where), "word", builtin="flux", id="builtin-flux"),
        AutoTagRule(["BG"], ["BG"], list(where), "word", builtin="bg", id="builtin-bg"),
        AutoTagRule(["debg", "de-background", "debackground", "de background", "de_background"],
                    ["De-background"], list(where), "word", builtin="debg", id="builtin-debg"),
    ]


BUILTIN_IDS = ("flux", "bg", "debg")


def normalize_rules(raw) -> list[AutoTagRule]:
    """Stored rules (list of dicts) → rules, with any missing built-in rule put back first."""
    rules = [rule for rule in (AutoTagRule.from_dict(v) for v in (raw or [])) if rule is not None]
    present = {rule.builtin for rule in rules if rule.builtin}
    missing = [rule for rule in builtin_rules() if rule.builtin not in present]
    return missing + rules


def is_shipped(rule: AutoTagRule) -> bool:
    return bool(rule.builtin) and not rule.edited


@dataclass
class EntryText:
    """What the rules look at for one file."""
    relative_path: str
    log_name: str = ""
    file_name: str = ""
    comment: str = ""
    sweep_dimension: str = ""          # only the unedited built-in rules looked here
    metadata_text: str = ""            # ditto (Flux: 'flux' anywhere in the metadata)

    def field_text(self, name: str) -> str:
        if name == "file":
            return Path(self.file_name or self.relative_path).name
        if name == "log":
            return self.log_name or ""
        if name == "path":
            return self.relative_path or ""
        if name == "comment":
            return self.comment or ""
        return ""


def _compiled(rule: AutoTagRule):
    flags = 0 if rule.case_sensitive else re.IGNORECASE
    parts = []
    for keyword in rule.keywords:
        if rule.mode == "regex":
            parts.append(f"(?:{keyword})")
        elif rule.mode == "word":
            parts.append(rf"(?<![^\W_]){re.escape(keyword)}(?![^\W_])")
        else:
            parts.append(re.escape(keyword))
    try:
        return re.compile("|".join(parts), flags) if parts else None
    except re.error:
        return None


def _shipped_match(rule: AutoTagRule, text: EntryText) -> bool:
    names = [n for n in (text.relative_path, text.log_name, text.file_name, text.sweep_dimension) if n]
    if rule.builtin == "flux":
        return (any(_FLUX_RE.search(Path(n).stem) for n in names)
                or "flux" in (text.metadata_text or "").casefold())
    pattern = _BG_RE if rule.builtin == "bg" else _DEBG_RE
    return any(pattern.search(n) for n in names)


class RuleMatcher:
    """Compiled once for a batch of files."""

    def __init__(self, rules: list[AutoTagRule]):
        self.rules = []
        for rule in rules:
            if not rule.enabled or not rule.tags:
                continue
            if is_shipped(rule):
                self.rules.append((rule, None))
                continue
            if rule.problem():
                continue
            pattern = _compiled(rule)
            if pattern is not None:
                self.rules.append((rule, pattern))

    def tags_for(self, text: EntryText) -> list[tuple[AutoTagRule, list[str]]]:
        """(rule, its tags) for every rule that matches."""
        found = []
        for rule, pattern in self.rules:
            if pattern is None:
                hit = _shipped_match(rule, text)
            else:
                hit = any(pattern.search(text.field_text(name)) for name in rule.fields)
            if hit:
                found.append((rule, list(rule.tags)))
        return found


def preview(rule: AutoTagRule, text: EntryText) -> bool:
    """Does this one rule match (for the rule editor's test field)?"""
    return bool(RuleMatcher([AutoTagRule(**{**rule.to_dict(), "enabled": True})]).tags_for(text))
