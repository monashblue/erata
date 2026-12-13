from __future__ import annotations

import re
from typing import Collection, Mapping, Sequence

from core.models import (
    CATEGORY_KBBI,
    CONFIDENCE_HIGH,
    SEVERITY_ERROR,
    Issue,
    ParagraphSpan,
    iter_paragraph_spans,
    make_issue,
    preserve_case,
)

LEXICAL_WORD_PATTERN = re.compile(
    r"(?:\d+(?:[.,]\d+)+|[A-Za-zÀ-ÖØ-öø-ÿ0-9]+(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿ0-9]+)*)"
)


def normalize_lookup_key(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("’", "'").strip().lower())


def _phrase_to_regex(phrase: str) -> str:
    escaped = re.escape(phrase)
    escaped = escaped.replace(r"\ ", r"\s+")
    escaped = escaped.replace(r"\'", "'").replace("'", r"['’]")
    return escaped


def _overlaps_any(start: int, end: int, spans: Sequence[tuple[int, int]]) -> bool:
    return any(start < sp_end and end > sp_start for sp_start, sp_end in spans)


def detect_lexical_issues(
    text: str,
    kbbi_map: Mapping[str, str],
    user_dictionary: Mapping[str, str] | None = None,
    whitelist: Collection[str] | None = None,
    paragraph_spans: Sequence[ParagraphSpan] | None = None,
) -> list[Issue]:
    spans = (
        list(paragraph_spans)
        if paragraph_spans is not None
        else iter_paragraph_spans(text)
    )
    whitelist_set = frozenset(
        normalize_lookup_key(word) for word in (whitelist or ()) if word.strip()
    )

    # Kamus pribadi memiliki prioritas lebih tinggi daripada kamus KBBI bawaan
    single_entries: dict[str, tuple[str, str]] = {}
    multi_entries: dict[str, tuple[str, str]] = {}

    for raw_key, raw_val in kbbi_map.items():
        key = normalize_lookup_key(raw_key)
        val = raw_val.strip()
        if not key or not val or key in whitelist_set:
            continue
        target = multi_entries if " " in key else single_entries
        target[key] = (val, "kbbi_nonstandard")

    for raw_key, raw_val in (user_dictionary or {}).items():
        key = normalize_lookup_key(raw_key)
        val = raw_val.strip()
        if not key or not val or key in whitelist_set:
            continue
        target = multi_entries if " " in key else single_entries
        target[key] = (val, "user_custom_dict")

    multi_pattern: re.Pattern[str] | None = None
    if multi_entries:
        sorted_phrases = sorted(multi_entries.keys(), key=len, reverse=True)
        joined = "|".join(_phrase_to_regex(phrase) for phrase in sorted_phrases)
        multi_pattern = re.compile(rf"(?<!\w)(?:{joined})(?!\w)", re.IGNORECASE)

    issues: list[Issue] = []

    for span in spans:
        line = span.text
        occupied: list[tuple[int, int]] = []

        if multi_pattern is not None:
            for match in multi_pattern.finditer(line):
                raw_match = match.group(0)
                norm_key = normalize_lookup_key(raw_match)
                if norm_key in whitelist_set or norm_key not in multi_entries:
                    continue
                base_suggestion, rule_id = multi_entries[norm_key]
                suggestion = preserve_case(raw_match, base_suggestion)
                if suggestion == raw_match:
                    continue

                occupied.append(match.span())
                source_label = (
                    "kamus pribadi" if rule_id == "user_custom_dict" else "KBBI"
                )
                issues.append(
                    make_issue(
                        text=text,
                        rule_id=rule_id,
                        category=CATEGORY_KBBI,
                        severity=SEVERITY_ERROR,
                        confidence=CONFIDENCE_HIGH,
                        start=span.start + match.start(),
                        end=span.start + match.end(),
                        paragraph_index=span.index,
                        suggestion=suggestion,
                        replacement_safe=True,
                        message=(
                            f"Bentuk '{raw_match}' disarankan diubah menjadi "
                            f"'{suggestion}' ({source_label})."
                        ),
                    )
                )

        if single_entries:
            for match in LEXICAL_WORD_PATTERN.finditer(line):
                if _overlaps_any(match.start(), match.end(), occupied):
                    continue
                raw_word = match.group(0)
                norm_key = normalize_lookup_key(raw_word)
                if norm_key in whitelist_set or norm_key not in single_entries:
                    continue
                base_suggestion, rule_id = single_entries[norm_key]
                suggestion = preserve_case(raw_word, base_suggestion)
                if suggestion == raw_word:
                    continue

                source_label = (
                    "kamus pribadi" if rule_id == "user_custom_dict" else "KBBI"
                )
                issues.append(
                    make_issue(
                        text=text,
                        rule_id=rule_id,
                        category=CATEGORY_KBBI,
                        severity=SEVERITY_ERROR,
                        confidence=CONFIDENCE_HIGH,
                        start=span.start + match.start(),
                        end=span.start + match.end(),
                        paragraph_index=span.index,
                        suggestion=suggestion,
                        replacement_safe=True,
                        message=(
                            f"Kata '{raw_word}' tidak baku menurut {source_label}. "
                            f"Gunakan '{suggestion}'."
                        ),
                    )
                )

    return issues