from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Collection, Mapping, Sequence

from core.reader import (
    EmptyInputError,
    InvalidConfigError,
    load_kbbi_nonstandard,
    load_stopwords,
    normalize_text,
)

READING_SPEED_WPM = 200
DEFAULT_MAX_SENTENCE_WORDS = 25
DEFAULT_MAX_PARAGRAPH_WORDS = 120
DEFAULT_MIN_WORD_REPETITION = 3
MIN_REPETITION_WORD_LENGTH = 3

COMMON_ABBREVIATIONS: tuple[str, ...] = (
    "Dr.",
    "Prof.",
    "S.H.",
    "S.E.",
    "M.Pd.",
    "M.Si.",
    "dkk.",
    "dll.",
    "dsb.",
    "dst.",
    "No.",
    "Hlm.",
    "Rp.",
    "Yth.",
    "a.n.",
    "u.b.",
)

WORD_PATTERN = re.compile(
    r"(?:\d+(?:[.,]\d+)+|[A-Za-zÀ-ÖØ-öø-ÿ0-9]+(?:[-'][A-Za-zÀ-ÖØ-öø-ÿ0-9]+)*)"
)


@dataclass(frozen=True)
class AnalysisConfig:
    max_sentence_words: int = DEFAULT_MAX_SENTENCE_WORDS
    max_paragraph_words: int = DEFAULT_MAX_PARAGRAPH_WORDS
    min_word_repetition: int = DEFAULT_MIN_WORD_REPETITION
    min_repetition_word_length: int = MIN_REPETITION_WORD_LENGTH

    def __post_init__(self) -> None:
        if self.max_sentence_words < 1:
            raise InvalidConfigError("Batas maksimal kata per kalimat minimal 1.")
        if self.max_paragraph_words < 1:
            raise InvalidConfigError("Batas maksimal kata per paragraf minimal 1.")
        if self.min_word_repetition < 2:
            raise InvalidConfigError(
                "Batas minimal pengulangan kata per paragraf minimal 2."
            )
        if self.min_repetition_word_length < 1:
            raise InvalidConfigError("Panjang minimal kata repetisi minimal 1 huruf.")


@dataclass(frozen=True)
class BasicStats:
    word_count: int
    char_count_with_spaces: int
    char_count_without_spaces: int
    sentence_count: int
    paragraph_count: int
    avg_words_per_sentence: float
    reading_time_minutes: int


@dataclass(frozen=True)
class LongSentenceFinding:
    paragraph_index: int
    sentence_index: int
    text: str
    word_count: int


@dataclass(frozen=True)
class DenseParagraphFinding:
    paragraph_index: int
    snippet: str
    word_count: int


@dataclass(frozen=True)
class RepeatedWord:
    word: str
    count: int


@dataclass(frozen=True)
class ParagraphRepetitionFinding:
    paragraph_index: int
    snippet: str
    repeated_words: tuple[RepeatedWord, ...]


@dataclass(frozen=True)
class NonStandardWordFinding:
    word: str
    suggestion: str
    count: int


@dataclass(frozen=True)
class AnalysisResult:
    stats: BasicStats
    paragraphs: tuple[str, ...]
    long_sentences: tuple[LongSentenceFinding, ...]
    dense_paragraphs: tuple[DenseParagraphFinding, ...]
    word_repetitions: tuple[ParagraphRepetitionFinding, ...]
    nonstandard_words: tuple[NonStandardWordFinding, ...]
    config: AnalysisConfig


def extract_words(text: str) -> list[str]:
    return WORD_PATTERN.findall(text)


def split_paragraphs(text: str) -> list[str]:
    normalized = normalize_text(text)
    return [line.strip() for line in normalized.split("\n") if line.strip()]


def make_snippet(text: str, max_chars: int = 100) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= max_chars:
        return compact
    cutoff = compact[:max_chars].rsplit(" ", 1)[0]
    return f"{cutoff or compact[:max_chars]}..."


def split_sentences(
    paragraph: str,
    abbreviations: Sequence[str] = COMMON_ABBREVIATIONS,
) -> list[str]:
    cleaned = paragraph.strip()
    if not cleaned:
        return []

    dot_placeholder = "\x00DOT\x00"
    while dot_placeholder in cleaned:
        dot_placeholder += "_"

    # Lindungi titik di dalam angka desimal/ribuan (misal 3.5 atau 50.000)
    protected = re.sub(r"(?<=\d)\.(?=\d)", dot_placeholder, cleaned)

    # Lindungi titik pada singkatan umum bahasa Indonesia sebelum pemecahan kalimat
    for abbr in sorted(abbreviations, key=len, reverse=True):
        escaped = re.escape(abbr)
        pattern = re.compile(rf"(?i)(?<!\w){escaped}")
        protected = pattern.sub(
            lambda match: match.group(0).replace(".", dot_placeholder),
            protected,
        )

    marked = re.sub(r'([.!?]+["\'”’)\]]*)\s+', r"\1\n", protected)

    # Abaikan segmen yang hanya berisi simbol/tanda baca (misal "---" atau "...")
    sentences: list[str] = []
    for part in marked.split("\n"):
        restored = part.replace(dot_placeholder, ".").strip()
        if restored and WORD_PATTERN.search(restored):
            sentences.append(restored)
    return sentences


def _calculate_stats(
    normalized_text: str,
    paragraphs: Sequence[str],
    sentences_by_paragraph: Sequence[Sequence[str]],
) -> BasicStats:
    word_count = len(extract_words(normalized_text))
    char_count_with_spaces = len(normalized_text)
    char_count_without_spaces = len(re.sub(r"\s+", "", normalized_text))
    sentence_count = sum(len(sentences) for sentences in sentences_by_paragraph)
    paragraph_count = len(paragraphs)

    avg_words_per_sentence = (
        round(word_count / sentence_count, 2) if sentence_count > 0 else 0.0
    )
    reading_time_minutes = (
        max(1, math.ceil(word_count / READING_SPEED_WPM)) if word_count > 0 else 0
    )

    return BasicStats(
        word_count=word_count,
        char_count_with_spaces=char_count_with_spaces,
        char_count_without_spaces=char_count_without_spaces,
        sentence_count=sentence_count,
        paragraph_count=paragraph_count,
        avg_words_per_sentence=avg_words_per_sentence,
        reading_time_minutes=reading_time_minutes,
    )


def calculate_basic_stats(
    text: str,
    abbreviations: Sequence[str] = COMMON_ABBREVIATIONS,
) -> BasicStats:
    normalized = normalize_text(text).strip()
    if not normalized:
        raise EmptyInputError(
            "Naskah kosong. Masukkan atau unggah teks terlebih dahulu."
        )

    paragraphs = split_paragraphs(normalized)
    sentences_by_paragraph = [split_sentences(p, abbreviations) for p in paragraphs]
    return _calculate_stats(normalized, paragraphs, sentences_by_paragraph)


def detect_long_sentences(
    paragraphs: Sequence[str],
    max_words: int = DEFAULT_MAX_SENTENCE_WORDS,
    abbreviations: Sequence[str] = COMMON_ABBREVIATIONS,
    sentences_by_paragraph: Sequence[Sequence[str]] | None = None,
) -> list[LongSentenceFinding]:
    grouped_sentences = (
        sentences_by_paragraph
        if sentences_by_paragraph is not None
        else [split_sentences(p, abbreviations) for p in paragraphs]
    )

    findings: list[LongSentenceFinding] = []
    for p_idx, sentences in enumerate(grouped_sentences, start=1):
        for s_idx, sentence in enumerate(sentences, start=1):
            word_count = len(extract_words(sentence))
            if word_count > max_words:
                findings.append(
                    LongSentenceFinding(
                        paragraph_index=p_idx,
                        sentence_index=s_idx,
                        text=sentence,
                        word_count=word_count,
                    )
                )
    return findings


def detect_dense_paragraphs(
    paragraphs: Sequence[str],
    max_words: int = DEFAULT_MAX_PARAGRAPH_WORDS,
    snippet_max_chars: int = 100,
) -> list[DenseParagraphFinding]:
    findings: list[DenseParagraphFinding] = []
    for p_idx, paragraph in enumerate(paragraphs, start=1):
        word_count = len(extract_words(paragraph))
        if word_count > max_words:
            findings.append(
                DenseParagraphFinding(
                    paragraph_index=p_idx,
                    snippet=make_snippet(paragraph, snippet_max_chars),
                    word_count=word_count,
                )
            )
    return findings


def detect_word_repetitions(
    paragraphs: Sequence[str],
    min_count: int = DEFAULT_MIN_WORD_REPETITION,
    stopwords: Collection[str] | None = None,
    min_word_length: int = MIN_REPETITION_WORD_LENGTH,
    snippet_max_chars: int = 100,
) -> list[ParagraphRepetitionFinding]:
    active_stopwords = load_stopwords() if stopwords is None else stopwords
    normalized_stopwords = (
        active_stopwords
        if isinstance(active_stopwords, (set, frozenset))
        else frozenset(w.lower() for w in active_stopwords)
    )

    findings: list[ParagraphRepetitionFinding] = []
    for p_idx, paragraph in enumerate(paragraphs, start=1):
        candidate_words = [
            word.lower()
            for word in extract_words(paragraph)
            if len(word) >= min_word_length
            and any(ch.isalpha() for ch in word)
            and word.lower() not in normalized_stopwords
        ]
        counts = Counter(candidate_words)
        repeated = sorted(
            (RepeatedWord(word=w, count=c) for w, c in counts.items() if c >= min_count),
            key=lambda item: (-item.count, item.word),
        )
        if repeated:
            findings.append(
                ParagraphRepetitionFinding(
                    paragraph_index=p_idx,
                    snippet=make_snippet(paragraph, snippet_max_chars),
                    repeated_words=tuple(repeated),
                )
            )
    return findings


def detect_nonstandard_words(
    text: str,
    kbbi_map: Mapping[str, str] | None = None,
) -> list[NonStandardWordFinding]:
    active_map = load_kbbi_nonstandard() if kbbi_map is None else kbbi_map
    # Pencocokan berbasis token utuh dari WORD_PATTERN menjamin perilaku whole-word
    normalized_map = {k.lower(): v for k, v in active_map.items()}
    counts = Counter(
        word.lower()
        for word in extract_words(text)
        if word.lower() in normalized_map
    )
    return sorted(
        (
            NonStandardWordFinding(
                word=word,
                suggestion=normalized_map[word],
                count=count,
            )
            for word, count in counts.items()
        ),
        key=lambda item: (-item.count, item.word),
    )


def analyze_text(
    text: str,
    config: AnalysisConfig | None = None,
    stopwords: Collection[str] | None = None,
    kbbi_map: Mapping[str, str] | None = None,
    abbreviations: Sequence[str] = COMMON_ABBREVIATIONS,
) -> AnalysisResult:
    active_config = config or AnalysisConfig()
    active_stopwords = load_stopwords() if stopwords is None else stopwords
    active_kbbi = load_kbbi_nonstandard() if kbbi_map is None else kbbi_map

    normalized = normalize_text(text).strip()
    if not normalized:
        raise EmptyInputError(
            "Naskah kosong. Masukkan atau unggah teks terlebih dahulu."
        )

    paragraphs = split_paragraphs(normalized)
    sentences_by_paragraph = [split_sentences(p, abbreviations) for p in paragraphs]

    stats = _calculate_stats(normalized, paragraphs, sentences_by_paragraph)
    long_sentences = detect_long_sentences(
        paragraphs=paragraphs,
        max_words=active_config.max_sentence_words,
        abbreviations=abbreviations,
        sentences_by_paragraph=sentences_by_paragraph,
    )
    dense_paragraphs = detect_dense_paragraphs(
        paragraphs=paragraphs,
        max_words=active_config.max_paragraph_words,
    )
    word_repetitions = detect_word_repetitions(
        paragraphs=paragraphs,
        min_count=active_config.min_word_repetition,
        stopwords=active_stopwords,
        min_word_length=active_config.min_repetition_word_length,
    )
    nonstandard_words = detect_nonstandard_words(normalized, kbbi_map=active_kbbi)

    return AnalysisResult(
        stats=stats,
        paragraphs=tuple(paragraphs),
        long_sentences=tuple(long_sentences),
        dense_paragraphs=tuple(dense_paragraphs),
        word_repetitions=tuple(word_repetitions),
        nonstandard_words=tuple(nonstandard_words),
        config=active_config,
    )