from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Sequence

CATEGORY_MECHANICAL = "ejaan_mekanis"
CATEGORY_EYD = "eyd"
CATEGORY_KBBI = "kbbi"
CATEGORY_STYLE = "gaya"

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"
SEVERITY_INFO = "info"

CONFIDENCE_HIGH = "high"
CONFIDENCE_REVIEW = "review"


@dataclass(frozen=True)
class ParagraphSpan:
    index: int
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class Issue:
    id: str
    rule_id: str
    category: str
    severity: str
    confidence: str
    start: int
    end: int
    paragraph_index: int
    original: str
    suggestion: str | None
    replacement_safe: bool
    message: str
    context_before: str
    context_after: str | None

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "rule_id": self.rule_id,
            "category": self.category,
            "severity": self.severity,
            "confidence": self.confidence,
            "start": self.start,
            "end": self.end,
            "paragraph_index": self.paragraph_index,
            "original": self.original,
            "suggestion": self.suggestion,
            "replacement_safe": self.replacement_safe,
            "message": self.message,
            "context_before": self.context_before,
            "context_after": self.context_after,
        }


def iter_paragraph_spans(text: str) -> list[ParagraphSpan]:
    """Memecah teks menjadi baris non-kosong dengan offset tepat terhadap teks asal."""
    spans: list[ParagraphSpan] = []
    cursor = 0
    paragraph_index = 0

    for line in text.split("\n"):
        line_end = cursor + len(line)
        if line.strip():
            paragraph_index += 1
            spans.append(
                ParagraphSpan(
                    index=paragraph_index,
                    start=cursor,
                    end=line_end,
                    text=line,
                )
            )
        cursor = line_end + 1

    return spans


def preserve_case(original: str, suggestion: str) -> str:
    """Menyesuaikan kapitalisasi saran mengikuti pola huruf teks asli."""
    if not original or not suggestion:
        return suggestion

    alpha_chars = [ch for ch in original if ch.isalpha()]
    if not alpha_chars:
        return suggestion

    if len(alpha_chars) > 1 and all(ch.isupper() for ch in alpha_chars):
        return suggestion.upper()

    if original[0].isupper():
        return suggestion[0].upper() + suggestion[1:]

    return suggestion


def build_context_preview(
    text: str,
    start: int,
    end: int,
    suggestion: str | None = None,
    radius: int = 40,
) -> tuple[str, str | None]:
    """Membuat cuplikan Sebelum dan Sesudah dalam satu baris agar konteks tetap rapi."""
    line_start = text.rfind("\n", 0, start) + 1
    line_end_idx = text.find("\n", end)
    line_end = len(text) if line_end_idx == -1 else line_end_idx

    win_start = max(line_start, start - radius)
    win_end = min(line_end, end + radius)

    if win_start > line_start:
        space_pos = text.find(" ", win_start, start)
        if space_pos != -1 and space_pos + 1 < start:
            win_start = space_pos + 1

    if win_end < line_end:
        space_pos = text.rfind(" ", end, win_end)
        if space_pos != -1 and space_pos > end:
            win_end = space_pos

    prefix = "..." if win_start > line_start else ""
    suffix = "..." if win_end < line_end else ""

    left = text[win_start:start]
    target = text[start:end]
    right = text[end:win_end]

    context_before = f"{prefix}{left}{target}{right}{suffix}"
    context_after = (
        f"{prefix}{left}{suggestion}{right}{suffix}"
        if suggestion is not None
        else None
    )
    return context_before, context_after


def make_issue(
    *,
    text: str,
    rule_id: str,
    category: str,
    severity: str,
    confidence: str,
    start: int,
    end: int,
    paragraph_index: int,
    suggestion: str | None,
    replacement_safe: bool,
    message: str,
    issue_id: str = "",
) -> Issue:
    original = text[start:end]
    context_before, context_after = build_context_preview(
        text=text,
        start=start,
        end=end,
        suggestion=suggestion,
    )
    return Issue(
        id=issue_id,
        rule_id=rule_id,
        category=category,
        severity=severity,
        confidence=confidence,
        start=start,
        end=end,
        paragraph_index=paragraph_index,
        original=original,
        suggestion=suggestion,
        replacement_safe=replacement_safe,
        message=message,
        context_before=context_before,
        context_after=context_after,
    )


def assign_issue_ids(issues: Sequence[Issue]) -> list[Issue]:
    """Mengurutkan temuan berdasarkan posisi dan memberi ID deterministik."""
    ordered = sorted(
        issues,
        key=lambda item: (item.start, item.end, item.category, item.rule_id),
    )
    return [
        replace(item, id=f"iss-{idx:04d}")
        for idx, item in enumerate(ordered, start=1)
    ]

def overlaps_any(start: int, end: int, spans: Sequence[tuple[int, int]]) -> bool:
    return any(start < sp_end and end > sp_start for sp_start, sp_end in spans)


def phrase_to_regex(phrase: str) -> str:
    """Ubah frasa kamus menjadi pola regex: spasi fleksibel, apostrof lurus/lengkung."""
    escaped = re.escape(phrase)
    escaped = escaped.replace(r"\ ", r"\s+")
    escaped = escaped.replace(r"\'", "'").replace("'", r"['’]")
    return escaped
