from __future__ import annotations

import re
from typing import Sequence

from core.analyzer import COMMON_ABBREVIATIONS
from core.models import (
    CATEGORY_MECHANICAL,
    CONFIDENCE_HIGH,
    CONFIDENCE_REVIEW,
    SEVERITY_WARNING,
    Issue,
    ParagraphSpan,
    iter_paragraph_spans,
    make_issue,
)

URL_OR_EMAIL_PATTERN = re.compile(
    r"(?:https?://\S+|www\.\S+|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})",
    re.IGNORECASE,
)
DOUBLE_SPACE_PATTERN = re.compile(r"(?<=\S)[ \t]{2,}(?=\S)")
# Lindungi elipsis (...) dan ekstensi file (.docx, .txt) agar tidak salah ditandai
SPACE_BEFORE_PUNCT_PATTERN = re.compile(r"(?<=\S)[ \t]+([,;:!?)\]]|\.(?!\.|\w))")
SPACE_AFTER_OPEN_PUNCT_PATTERN = re.compile(r"([(\[])[ \t]+(?=[^\s)\]])")
MISSING_SPACE_PUNCT_PATTERN = re.compile(r"([,;:!?])([A-Za-zÀ-ÖØ-öø-ÿ])")
MISSING_SPACE_PERIOD_PATTERN = re.compile(
    r"(?<!\.)(\.)([A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+)(?!\.)"
)
SENTENCE_BOUNDARY_PATTERN = re.compile(r'([.!?]+)["\'”’)\]]*[ \t]+')
FIRST_WORD_PATTERN = re.compile(
    r"[A-Za-zÀ-ÖØ-öø-ÿ0-9]+(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿ0-9]+)*"
)
SKIP_CAP_LINE_PREFIX = re.compile(r"^\s*(?:[-*+]\s|\d+[.)]\s|```|>)")
HEADING_OR_OPEN_PREFIX = re.compile(r'^\s*(?:#{1,6}\s+)?["“(\[]*\s*')

PAIRED_DELIMITERS: tuple[tuple[str, str, str], ...] = (
    ("(", ")", "tanda kurung"),
    ("[", "]", "tanda kurung siku"),
    ("“", "”", "tanda petik lengkung"),
)


def _find_url_email_spans(line: str) -> list[tuple[int, int]]:
    return [m.span() for m in URL_OR_EMAIL_PATTERN.finditer(line)]


def _find_abbreviation_spans(
    line: str,
    abbreviations: Sequence[str],
) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for abbr in abbreviations:
        pattern = re.compile(rf"(?i)(?<!\w){re.escape(abbr)}")
        spans.extend(m.span() for m in pattern.finditer(line))
    return spans


def _overlaps_any(start: int, end: int, spans: Sequence[tuple[int, int]]) -> bool:
    return any(start < sp_end and end > sp_start for sp_start, sp_end in spans)


def _should_flag_lowercase_word(word: str) -> bool:
    if not word or not word[0].isalpha():
        return False
    if not word[0].islower():
        return False
    # Abaikan istilah dengan huruf besar internal seperti macOS, iOS, iPhone, pH
    if any(ch.isupper() for ch in word[1:]):
        return False
    return True


def _check_spacing_and_punctuation(
    full_text: str,
    span: ParagraphSpan,
    url_spans: Sequence[tuple[int, int]],
) -> list[Issue]:
    issues: list[Issue] = []
    line = span.text
    space_before_spans: list[tuple[int, int]] = []

    for match in SPACE_BEFORE_PUNCT_PATTERN.finditer(line):
        if _overlaps_any(match.start(), match.end(), url_spans):
            continue
        punct = match.group(1)
        space_before_spans.append(match.span())
        issues.append(
            make_issue(
                text=full_text,
                rule_id="mech_space_before_punct",
                category=CATEGORY_MECHANICAL,
                severity=SEVERITY_WARNING,
                confidence=CONFIDENCE_HIGH,
                start=span.start + match.start(),
                end=span.start + match.end(),
                paragraph_index=span.index,
                suggestion=punct,
                replacement_safe=True,
                message=f"Hapus spasi sebelum tanda baca '{punct}'.",
            )
        )

    for match in DOUBLE_SPACE_PATTERN.finditer(line):
        if _overlaps_any(match.start(), match.end(), space_before_spans):
            continue
        issues.append(
            make_issue(
                text=full_text,
                rule_id="mech_double_space",
                category=CATEGORY_MECHANICAL,
                severity=SEVERITY_WARNING,
                confidence=CONFIDENCE_HIGH,
                start=span.start + match.start(),
                end=span.start + match.end(),
                paragraph_index=span.index,
                suggestion=" ",
                replacement_safe=True,
                message="Terdapat spasi ganda di antara kata. Gunakan satu spasi saja.",
            )
        )

    for match in SPACE_AFTER_OPEN_PUNCT_PATTERN.finditer(line):
        if _overlaps_any(match.start(), match.end(), url_spans):
            continue
        opener = match.group(1)
        issues.append(
            make_issue(
                text=full_text,
                rule_id="mech_space_after_open_punct",
                category=CATEGORY_MECHANICAL,
                severity=SEVERITY_WARNING,
                confidence=CONFIDENCE_HIGH,
                start=span.start + match.start(),
                end=span.start + match.end(),
                paragraph_index=span.index,
                suggestion=opener,
                replacement_safe=True,
                message=f"Hapus spasi tepat setelah tanda pembuka '{opener}'.",
            )
        )

    for match in MISSING_SPACE_PUNCT_PATTERN.finditer(line):
        if _overlaps_any(match.start(), match.end(), url_spans):
            continue
        punct, next_char = match.group(1), match.group(2)
        issues.append(
            make_issue(
                text=full_text,
                rule_id="mech_missing_space_after_punct",
                category=CATEGORY_MECHANICAL,
                severity=SEVERITY_WARNING,
                confidence=CONFIDENCE_HIGH,
                start=span.start + match.start(),
                end=span.start + match.end(),
                paragraph_index=span.index,
                suggestion=f"{punct} {next_char}",
                replacement_safe=True,
                message=f"Tambahkan satu spasi setelah tanda baca '{punct}'.",
            )
        )

    for match in MISSING_SPACE_PERIOD_PATTERN.finditer(line):
        if _overlaps_any(match.start(), match.end(), url_spans):
            continue
        period, next_word = match.group(1), match.group(2)
        issues.append(
            make_issue(
                text=full_text,
                rule_id="mech_missing_space_after_punct",
                category=CATEGORY_MECHANICAL,
                severity=SEVERITY_WARNING,
                confidence=CONFIDENCE_HIGH,
                start=span.start + match.start(),
                end=span.start + match.end(),
                paragraph_index=span.index,
                suggestion=f"{period} {next_word}",
                replacement_safe=True,
                message="Tambahkan satu spasi setelah tanda titik.",
            )
        )

    return issues


def _check_unmatched_pairs(full_text: str, span: ParagraphSpan) -> list[Issue]:
    issues: list[Issue] = []
    line = span.text

    for opener, closer, label in PAIRED_DELIMITERS:
        stack: list[int] = []
        for idx, ch in enumerate(line):
            if ch == opener:
                stack.append(idx)
            elif ch == closer:
                if stack:
                    stack.pop()
                else:
                    issues.append(
                        make_issue(
                            text=full_text,
                            rule_id="mech_unmatched_pair",
                            category=CATEGORY_MECHANICAL,
                            severity=SEVERITY_WARNING,
                            confidence=CONFIDENCE_REVIEW,
                            start=span.start + idx,
                            end=span.start + idx + 1,
                            paragraph_index=span.index,
                            suggestion=None,
                            replacement_safe=False,
                            message=(
                                f"Penutup {label} '{closer}' tidak memiliki "
                                f"pasangan pembuka '{opener}' di paragraf ini."
                            ),
                        )
                    )
        for unclosed_idx in stack:
            issues.append(
                make_issue(
                    text=full_text,
                    rule_id="mech_unmatched_pair",
                    category=CATEGORY_MECHANICAL,
                    severity=SEVERITY_WARNING,
                    confidence=CONFIDENCE_REVIEW,
                    start=span.start + unclosed_idx,
                    end=span.start + unclosed_idx + 1,
                    paragraph_index=span.index,
                    suggestion=None,
                    replacement_safe=False,
                    message=(
                        f"Pembuka {label} '{opener}' belum ditutup dengan "
                        f"'{closer}' di paragraf ini."
                    ),
                )
            )

    straight_quotes = [idx for idx, ch in enumerate(line) if ch == '"']
    if len(straight_quotes) % 2 == 1:
        unmatched_idx = straight_quotes[-1]
        issues.append(
            make_issue(
                text=full_text,
                rule_id="mech_unmatched_pair",
                category=CATEGORY_MECHANICAL,
                severity=SEVERITY_WARNING,
                confidence=CONFIDENCE_REVIEW,
                start=span.start + unmatched_idx,
                end=span.start + unmatched_idx + 1,
                paragraph_index=span.index,
                suggestion=None,
                replacement_safe=False,
                message=(
                    'Tanda petik ganda (") tidak berpasangan pada paragraf ini. '
                    "Periksa apakah petik pembuka atau penutup terlewat."
                ),
            )
        )

    return issues


def _check_sentence_capitalization(
    full_text: str,
    span: ParagraphSpan,
    url_spans: Sequence[tuple[int, int]],
    abbr_spans: Sequence[tuple[int, int]],
) -> list[Issue]:
    line = span.text
    if SKIP_CAP_LINE_PREFIX.match(line):
        return []

    issues: list[Issue] = []

    prefix_match = HEADING_OR_OPEN_PREFIX.match(line)
    first_pos = prefix_match.end() if prefix_match else 0
    first_word_match = FIRST_WORD_PATTERN.match(line, first_pos)
    if first_word_match and not _overlaps_any(
        first_word_match.start(), first_word_match.end(), url_spans
    ):
        word = first_word_match.group(0)
        if _should_flag_lowercase_word(word):
            issues.append(
                make_issue(
                    text=full_text,
                    rule_id="mech_sentence_cap",
                    category=CATEGORY_MECHANICAL,
                    severity=SEVERITY_WARNING,
                    confidence=CONFIDENCE_REVIEW,
                    start=span.start + first_word_match.start(),
                    end=span.start + first_word_match.end(),
                    paragraph_index=span.index,
                    suggestion=word[0].upper() + word[1:],
                    replacement_safe=True,
                    message="Awal paragraf atau kalimat sebaiknya diawali huruf kapital.",
                )
            )

    for boundary in SENTENCE_BOUNDARY_PATTERN.finditer(line):
        punct = boundary.group(1)
        # Elipsis (...) di tengah kalimat boleh dilanjutkan huruf kecil
        if len(punct) >= 2 and set(punct) == {"."}:
            continue
        if _overlaps_any(boundary.start(1), boundary.end(1), abbr_spans):
            continue
        if _overlaps_any(boundary.start(1), boundary.end(1), url_spans):
            continue

        next_pos = boundary.end()
        while next_pos < len(line) and line[next_pos] in '"“(\'‘[':
            next_pos += 1

        word_match = FIRST_WORD_PATTERN.match(line, next_pos)
        if not word_match:
            continue
        if _overlaps_any(word_match.start(), word_match.end(), url_spans):
            continue

        word = word_match.group(0)
        if _should_flag_lowercase_word(word):
            issues.append(
                make_issue(
                    text=full_text,
                    rule_id="mech_sentence_cap",
                    category=CATEGORY_MECHANICAL,
                    severity=SEVERITY_WARNING,
                    confidence=CONFIDENCE_REVIEW,
                    start=span.start + word_match.start(),
                    end=span.start + word_match.end(),
                    paragraph_index=span.index,
                    suggestion=word[0].upper() + word[1:],
                    replacement_safe=True,
                    message="Kata pertama setelah akhir kalimat sebaiknya diawali huruf kapital.",
                )
            )

    return issues


def detect_mechanical_issues(
    text: str,
    paragraph_spans: Sequence[ParagraphSpan] | None = None,
    abbreviations: Sequence[str] = COMMON_ABBREVIATIONS,
) -> list[Issue]:
    spans = (
        list(paragraph_spans)
        if paragraph_spans is not None
        else iter_paragraph_spans(text)
    )
    issues: list[Issue] = []

    for span in spans:
        url_spans = _find_url_email_spans(span.text)
        abbr_spans = _find_abbreviation_spans(span.text, abbreviations)

        issues.extend(_check_spacing_and_punctuation(text, span, url_spans))
        issues.extend(_check_unmatched_pairs(text, span))
        issues.extend(
            _check_sentence_capitalization(text, span, url_spans, abbr_spans)
        )

    return issues