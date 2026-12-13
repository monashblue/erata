from __future__ import annotations

import html
from typing import Collection, Mapping, Sequence

from core.analyzer import (
    COMMON_ABBREVIATIONS,
    WORD_PATTERN,
    AnalysisResult,
    split_sentences,
)

HIGHLIGHTER_CSS = """
<style>
.sl-legend {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem 1.25rem;
    align-items: center;
    padding: 0.75rem 1rem;
    margin-bottom: 0.85rem;
    background-color: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-radius: 6px;
    font-size: 0.875rem;
    color: #1E293B;
}
.sl-legend-item {
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
}
.sl-swatch {
    display: inline-block;
    padding: 0.08rem 0.4rem;
    border-radius: 4px;
    font-size: 0.78rem;
    font-weight: 600;
}
.sl-preview {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 6px;
    padding: 1.5rem 1.75rem;
    color: #1C1917;
    font-family: Georgia, "Times New Roman", serif;
    font-size: 1.04rem;
    line-height: 1.85;
}
.sl-paragraph {
    margin: 0 0 1.1rem 0;
    word-wrap: break-word;
    overflow-wrap: anywhere;
}
.sl-paragraph:last-child {
    margin-bottom: 0;
}
.sl-pnum {
    display: inline-block;
    min-width: 2.1rem;
    margin-right: 0.45rem;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 0.75rem;
    font-weight: 600;
    color: #64748B;
    user-select: none;
}
.sl-long-sentence {
    background-color: #EFF6FF;
    border-bottom: 2px solid #2563EB;
    padding: 0.06rem 0.08rem;
    border-radius: 2px;
}
.sl-mark {
    padding: 0.05rem 0.25rem;
    border-radius: 3px;
    font-weight: 600;
}
.sl-nonstandard {
    background-color: #FEE2E2;
    color: #991B1B;
    border-bottom: 1px solid #DC2626;
}
.sl-repeat {
    background-color: #FEF3C7;
    color: #92400E;
    border-bottom: 1px solid #D97706;
}
.sl-both {
    background-color: #FEE2E2;
    color: #7F1D1D;
    border-bottom: 2px dashed #B45309;
}
@media (max-width: 640px) {
    .sl-preview {
        padding: 1rem 1.05rem;
        font-size: 0.98rem;
        line-height: 1.75;
    }
}
</style>
"""


def _highlight_words_in_segment(
    segment: str,
    nonstandard_map: Mapping[str, str],
    repeated_words: Collection[str],
    show_nonstandard: bool,
    show_repetitions: bool,
) -> str:
    if not show_nonstandard and not show_repetitions:
        return html.escape(segment, quote=True)

    parts: list[str] = []
    last_idx = 0

    for match in WORD_PATTERN.finditer(segment):
        start, end = match.span()
        if start > last_idx:
            parts.append(html.escape(segment[last_idx:start], quote=True))

        raw_word = match.group(0)
        escaped_word = html.escape(raw_word, quote=True)
        lower_word = raw_word.lower()

        is_nonstandard = show_nonstandard and lower_word in nonstandard_map
        is_repeated = show_repetitions and lower_word in repeated_words

        if is_nonstandard and is_repeated:
            suggestion = html.escape(nonstandard_map[lower_word], quote=True)
            title = f"Tidak baku (saran: {suggestion}) dan berulang di paragraf ini"
            parts.append(
                f'<mark class="sl-mark sl-both" title="{title}">{escaped_word}</mark>'
            )
        elif is_nonstandard:
            suggestion = html.escape(nonstandard_map[lower_word], quote=True)
            title = f"Saran baku KBBI: {suggestion}"
            parts.append(
                f'<mark class="sl-mark sl-nonstandard" title="{title}">{escaped_word}</mark>'
            )
        elif is_repeated:
            title = "Kata berulang di paragraf ini"
            parts.append(
                f'<mark class="sl-mark sl-repeat" title="{title}">{escaped_word}</mark>'
            )
        else:
            parts.append(escaped_word)

        last_idx = end

    if last_idx < len(segment):
        parts.append(html.escape(segment[last_idx:], quote=True))

    return "".join(parts)


def render_highlight_legend_html() -> str:
    return (
        '<div class="sl-legend" role="note" aria-label="Legenda warna sorotan">'
        '<span class="sl-legend-item">'
        '<span class="sl-swatch sl-long-sentence">Aa</span> Kalimat panjang'
        "</span>"
        '<span class="sl-legend-item">'
        '<span class="sl-swatch sl-nonstandard">Aa</span> Kata tidak baku'
        "</span>"
        '<span class="sl-legend-item">'
        '<span class="sl-swatch sl-repeat">Aa</span> Kata berulang'
        "</span>"
        '<span class="sl-legend-item">'
        '<span class="sl-swatch sl-both">Aa</span> Tidak baku &amp; berulang'
        "</span>"
        "</div>"
    )


def render_highlighted_html(
    result: AnalysisResult,
    show_long_sentences: bool = True,
    show_nonstandard: bool = True,
    show_repetitions: bool = True,
    abbreviations: Sequence[str] = COMMON_ABBREVIATIONS,
) -> str:
    long_sentence_lookup: dict[tuple[int, int], int] = {
        (item.paragraph_index, item.sentence_index): item.word_count
        for item in result.long_sentences
    }
    repeated_by_paragraph: dict[int, frozenset[str]] = {
        item.paragraph_index: frozenset(rw.word for rw in item.repeated_words)
        for item in result.word_repetitions
    }
    nonstandard_lookup: dict[str, str] = {
        item.word: item.suggestion for item in result.nonstandard_words
    }

    paragraph_blocks: list[str] = []

    for p_idx, paragraph in enumerate(result.paragraphs, start=1):
        repeated_words = repeated_by_paragraph.get(p_idx, frozenset())
        sentences = split_sentences(paragraph, abbreviations)

        rendered_parts: list[str] = []
        cursor = 0

        for s_idx, sentence in enumerate(sentences, start=1):
            pos = paragraph.find(sentence, cursor)
            if pos != -1:
                if pos > cursor:
                    rendered_parts.append(
                        html.escape(paragraph[cursor:pos], quote=True)
                    )
                cursor = pos + len(sentence)
            elif rendered_parts:
                rendered_parts.append(" ")

            inner_html = _highlight_words_in_segment(
                segment=sentence,
                nonstandard_map=nonstandard_lookup,
                repeated_words=repeated_words,
                show_nonstandard=show_nonstandard,
                show_repetitions=show_repetitions,
            )

            word_count = long_sentence_lookup.get((p_idx, s_idx))
            if show_long_sentences and word_count is not None:
                title = f"Kalimat panjang ({word_count} kata)"
                rendered_parts.append(
                    f'<span class="sl-long-sentence" title="{title}">{inner_html}</span>'
                )
            else:
                rendered_parts.append(inner_html)

        if cursor < len(paragraph):
            rendered_parts.append(html.escape(paragraph[cursor:], quote=True))

        paragraph_html = "".join(rendered_parts)
        paragraph_blocks.append(
            f'<p class="sl-paragraph"><span class="sl-pnum">P{p_idx}</span>{paragraph_html}</p>'
        )

    return f'<div class="sl-preview">{"".join(paragraph_blocks)}</div>'