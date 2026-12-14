from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Sequence

from core.reader import (
    EmptyInputError,
    InvalidConfigError,
    normalize_text,
)

READING_SPEED_WPM = 200
DEFAULT_MAX_SENTENCE_WORDS = 30
DEFAULT_MAX_PARAGRAPH_WORDS = 150
DEFAULT_MIN_WORD_REPETITION = 3
MIN_REPETITION_WORD_LENGTH = 4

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


def extract_words(text: str) -> list[str]:
    return WORD_PATTERN.findall(text)


def split_paragraphs(text: str) -> list[str]:
    normalized = normalize_text(text)
    return [line.strip() for line in normalized.split("\n") if line.strip()]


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
