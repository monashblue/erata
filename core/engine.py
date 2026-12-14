from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Collection, Mapping, Sequence

from core.analyzer import (
    COMMON_ABBREVIATIONS,
    AnalysisConfig,
    BasicStats,
    calculate_basic_stats,
    extract_words,
    split_sentences,
)
from core.models import (
    CATEGORY_EYD,
    CATEGORY_KBBI,
    CATEGORY_MECHANICAL,
    CATEGORY_STYLE,
    CONFIDENCE_REVIEW,
    SEVERITY_INFO,
    Issue,
    ParagraphSpan,
    assign_issue_ids,
    iter_paragraph_spans,
    make_issue,
)
from core.reader import (
    EmptyInputError,
    InvalidConfigError,
    load_bound_forms,
    load_di_ke_rules,
    load_kbbi_nonstandard,
    load_redundant_phrases,
    load_stopwords,
    load_user_dictionary,
    load_user_whitelist,
    normalize_text,
)
from core.rules_eyd import detect_eyd_issues
from core.rules_lexical import (
    LEXICAL_WORD_PATTERN,
    detect_lexical_issues,
    normalize_lookup_key,
)
from core.rules_mechanical import detect_mechanical_issues

RULE_PRIORITY: dict[str, int] = {
    "user_custom_dict": 100,
    "eyd_di_ke_split": 90,
    "eyd_di_passive_merge": 90,
    "eyd_bound_form": 85,
    "kbbi_nonstandard": 80,
    "eyd_redundant_phrase": 70,
    "mech_space_before_punct": 60,
    "mech_double_space": 60,
    "mech_space_after_open_punct": 60,
    "mech_missing_space_after_punct": 60,
    "mech_unmatched_pair": 55,
    "mech_sentence_cap": 50,
}


@dataclass(frozen=True)
class DocumentAnalysisResult:
    text: str
    stats: BasicStats
    issues: tuple[Issue, ...]
    summary: dict[str, int]
    config: AnalysisConfig

    def to_dict(self) -> dict[str, object]:
        # JavaScript menghitung posisi dalam unit UTF-16, Python per karakter Unicode.
        # Karakter di luar BMP (misal emoji) bernilai 2 di JS, sehingga posisi perlu digeser.
        shift = [0]
        for ch in self.text:
            shift.append(shift[-1] + (ord(ch) > 0xFFFF))
        issues = [
            {
                **issue.to_dict(),
                "start": issue.start + shift[issue.start],
                "end": issue.end + shift[issue.end],
            }
            for issue in self.issues
        ]
        return {
            "text": self.text,
            "stats": {
                "word_count": self.stats.word_count,
                "char_count_with_spaces": self.stats.char_count_with_spaces,
                "char_count_without_spaces": self.stats.char_count_without_spaces,
                "sentence_count": self.stats.sentence_count,
                "paragraph_count": self.stats.paragraph_count,
                "avg_words_per_sentence": self.stats.avg_words_per_sentence,
                "reading_time_minutes": self.stats.reading_time_minutes,
            },
            "summary": dict(self.summary),
            "config": {
                "max_sentence_words": self.config.max_sentence_words,
                "max_paragraph_words": self.config.max_paragraph_words,
                "min_word_repetition": self.config.min_word_repetition,
                "min_repetition_word_length": self.config.min_repetition_word_length,
            },
            "issues": issues,
        }


def apply_issue_to_text(
    text: str,
    start: int,
    end: int,
    suggestion: str,
) -> str:
    if start < 0 or end < start or end > len(text):
        raise InvalidConfigError(
            f"Rentang karakter ({start}, {end}) di luar batas panjang teks ({len(text)})."
        )
    return f"{text[:start]}{suggestion}{text[end:]}"


def _style_issue(
    text: str,
    span: ParagraphSpan,
    rule_id: str,
    start: int,
    end: int,
    message: str,
) -> Issue:
    return make_issue(
        text=text,
        rule_id=rule_id,
        category=CATEGORY_STYLE,
        severity=SEVERITY_INFO,
        confidence=CONFIDENCE_REVIEW,
        start=start,
        end=end,
        paragraph_index=span.index,
        suggestion=None,
        replacement_safe=False,
        message=message,
    )


def _dense_paragraph_issues(
    text: str, span: ParagraphSpan, config: AnalysisConfig
) -> list[Issue]:
    word_count = len(extract_words(span.text))
    if word_count <= config.max_paragraph_words:
        return []
    message = (
        f"Paragraf {span.index} terdiri atas {word_count} kata "
        f"(batas: {config.max_paragraph_words} kata). "
        "Pertimbangkan memecahnya menjadi dua paragraf agar lebih mudah dipindai."
    )
    return [
        _style_issue(text, span, "style_dense_paragraph", span.start, span.end, message)
    ]


def _long_sentence_issues(
    text: str,
    span: ParagraphSpan,
    config: AnalysisConfig,
    abbreviations: Sequence[str],
) -> list[Issue]:
    issues: list[Issue] = []
    cursor = 0
    for s_idx, sentence in enumerate(
        split_sentences(span.text, abbreviations=abbreviations), start=1
    ):
        pos = span.text.find(sentence, cursor)
        if pos == -1:
            continue
        cursor = pos + len(sentence)
        word_count = len(extract_words(sentence))
        if word_count > config.max_sentence_words:
            message = (
                f"Kalimat {s_idx} di paragraf {span.index} memiliki "
                f"{word_count} kata (batas: {config.max_sentence_words} kata). "
                "Pertimbangkan memecah kalimat atau memangkas klausa berlebih."
            )
            start = span.start + pos
            issues.append(
                _style_issue(
                    text, span, "style_long_sentence", start, start + len(sentence), message
                )
            )
    return issues


def _repeated_word_issues(
    text: str,
    span: ParagraphSpan,
    config: AnalysisConfig,
    stopwords: Collection[str],
    whitelist_set: Collection[str],
) -> list[Issue]:
    word_matches = list(LEXICAL_WORD_PATTERN.finditer(span.text))
    counts: Counter[str] = Counter()
    for match in word_matches:
        raw_word = match.group(0)
        norm_word = normalize_lookup_key(raw_word)
        if (
            len(raw_word) >= config.min_repetition_word_length
            and any(ch.isalpha() for ch in raw_word)
            and norm_word not in stopwords
            and norm_word not in whitelist_set
        ):
            counts[norm_word] += 1

    issues: list[Issue] = []
    for match in word_matches:
        norm_word = normalize_lookup_key(match.group(0))
        count = counts.get(norm_word, 0)
        if count < config.min_word_repetition:
            continue
        message = (
            f"Kata '{norm_word}' muncul {count} kali di paragraf {span.index}. "
            "Pertimbangkan memakai sinonim atau menyusun ulang kalimat."
        )
        issues.append(
            _style_issue(
                text,
                span,
                "style_word_repetition",
                span.start + match.start(),
                span.start + match.end(),
                message,
            )
        )
    return issues


def detect_style_issues(
    text: str,
    paragraph_spans: Sequence[ParagraphSpan],
    config: AnalysisConfig,
    stopwords: Collection[str],
    whitelist: Collection[str] | None = None,
    abbreviations: Sequence[str] = COMMON_ABBREVIATIONS,
) -> list[Issue]:
    normalized_stopwords = (
        stopwords
        if isinstance(stopwords, (set, frozenset))
        else frozenset(w.lower() for w in stopwords)
    )
    whitelist_set = frozenset(
        normalize_lookup_key(word) for word in (whitelist or ()) if word.strip()
    )

    issues: list[Issue] = []
    for span in paragraph_spans:
        issues.extend(_dense_paragraph_issues(text, span, config))
        issues.extend(_long_sentence_issues(text, span, config, abbreviations))
        issues.extend(
            _repeated_word_issues(text, span, config, normalized_stopwords, whitelist_set)
        )
    return issues


def _deduplicate_same_span_issues(issues: Sequence[Issue]) -> list[Issue]:
    """Menghilangkan duplikasi aturan non-gaya pada rentang karakter identik."""
    style_issues: list[Issue] = []
    best_by_span: dict[tuple[int, int], Issue] = {}

    for item in issues:
        if item.category == CATEGORY_STYLE:
            style_issues.append(item)
            continue

        span_key = (item.start, item.end)
        existing = best_by_span.get(span_key)
        if existing is None:
            best_by_span[span_key] = item
            continue

        new_prio = RULE_PRIORITY.get(item.rule_id, 0)
        old_prio = RULE_PRIORITY.get(existing.rule_id, 0)
        if new_prio > old_prio:
            best_by_span[span_key] = item

    return [*best_by_span.values(), *style_issues]


def _build_summary(issues: Sequence[Issue]) -> dict[str, int]:
    counts = {
        "total": len(issues),
        CATEGORY_MECHANICAL: 0,
        CATEGORY_EYD: 0,
        CATEGORY_KBBI: 0,
        CATEGORY_STYLE: 0,
        "auto_fixable": 0,
        "review_needed": 0,
    }
    for item in issues:
        if item.category in counts:
            counts[item.category] += 1
        if item.replacement_safe and item.suggestion is not None:
            counts["auto_fixable"] += 1
        if item.confidence == CONFIDENCE_REVIEW:
            counts["review_needed"] += 1
    return counts


def analyze_document(
    text: str,
    config: AnalysisConfig | None = None,
    stopwords: Collection[str] | None = None,
    kbbi_map: Mapping[str, str] | None = None,
    bound_forms: Mapping[str, object] | None = None,
    di_ke_rules: Mapping[str, object] | None = None,
    redundant_phrases: Mapping[str, Mapping[str, str | None]] | None = None,
    user_dictionary: Mapping[str, str] | None = None,
    whitelist: Collection[str] | None = None,
    abbreviations: Sequence[str] = COMMON_ABBREVIATIONS,
) -> DocumentAnalysisResult:
    active_config = config or AnalysisConfig()
    normalized = normalize_text(text)
    if not normalized.strip():
        raise EmptyInputError(
            "Naskah kosong. Masukkan atau unggah teks terlebih dahulu."
        )

    active_stopwords = load_stopwords() if stopwords is None else stopwords
    active_kbbi = load_kbbi_nonstandard() if kbbi_map is None else kbbi_map
    active_bound = load_bound_forms() if bound_forms is None else bound_forms
    active_di_ke = load_di_ke_rules() if di_ke_rules is None else di_ke_rules
    active_redundant = (
        load_redundant_phrases() if redundant_phrases is None else redundant_phrases
    )
    active_user_dict = (
        load_user_dictionary() if user_dictionary is None else user_dictionary
    )
    active_whitelist = (
        load_user_whitelist() if whitelist is None else whitelist
    )

    paragraph_spans = iter_paragraph_spans(normalized)
    stats = calculate_basic_stats(normalized, abbreviations=abbreviations)

    raw_issues: list[Issue] = []
    raw_issues.extend(
        detect_mechanical_issues(
            text=normalized,
            paragraph_spans=paragraph_spans,
            abbreviations=abbreviations,
        )
    )
    raw_issues.extend(
        detect_eyd_issues(
            text=normalized,
            bound_forms=active_bound,
            di_ke_rules=active_di_ke,
            redundant_phrases=active_redundant,
            whitelist=active_whitelist,
            paragraph_spans=paragraph_spans,
        )
    )
    raw_issues.extend(
        detect_lexical_issues(
            text=normalized,
            kbbi_map=active_kbbi,
            user_dictionary=active_user_dict,
            whitelist=active_whitelist,
            paragraph_spans=paragraph_spans,
        )
    )
    raw_issues.extend(
        detect_style_issues(
            text=normalized,
            paragraph_spans=paragraph_spans,
            config=active_config,
            stopwords=active_stopwords,
            whitelist=active_whitelist,
            abbreviations=abbreviations,
        )
    )

    deduplicated = _deduplicate_same_span_issues(raw_issues)
    ordered_issues = tuple(assign_issue_ids(deduplicated))
    summary = _build_summary(ordered_issues)

    return DocumentAnalysisResult(
        text=normalized,
        stats=stats,
        issues=ordered_issues,
        summary=summary,
        config=active_config,
    )