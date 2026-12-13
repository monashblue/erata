from __future__ import annotations

import html
from pathlib import Path
from typing import Sequence

import streamlit as st

from core.analyzer import (
    DEFAULT_MAX_PARAGRAPH_WORDS,
    DEFAULT_MAX_SENTENCE_WORDS,
    DEFAULT_MIN_WORD_REPETITION,
    AnalysisConfig,
    AnalysisResult,
    analyze_text,
)
from core.highlighter import (
    HIGHLIGHTER_CSS,
    render_highlight_legend_html,
    render_highlighted_html,
)
from core.reader import (
    DEFAULT_KBBI_PATH,
    DEFAULT_STOPWORDS_PATH,
    SuntingLokalError,
    load_kbbi_nonstandard,
    load_stopwords,
    read_file_bytes,
)

APP_THEME_CSS = """
<style>
.block-container {
    max-width: 1080px;
    padding-top: 2rem;
    padding-bottom: 3rem;
}
.sl-header-title {
    margin: 0;
    font-size: 1.85rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: #1C1917;
}
.sl-header-subtitle {
    margin: 0.25rem 0 1.25rem 0;
    font-size: 0.95rem;
    color: #57534E;
}
.sl-empty-state {
    background-color: #FAFAF9;
    border: 1px dashed #D6D3D1;
    border-radius: 6px;
    padding: 1.25rem 1.4rem;
    color: #44403C;
    font-size: 0.94rem;
    line-height: 1.6;
}
.sl-finding-card {
    background-color: #FFFFFF;
    border: 1px solid #E7E5E4;
    border-left: 3px solid #0F766E;
    border-radius: 6px;
    padding: 0.85rem 1rem;
    margin-bottom: 0.7rem;
}
.sl-finding-meta {
    font-size: 0.82rem;
    font-weight: 600;
    color: #0F766E;
    margin-bottom: 0.3rem;
}
.sl-finding-body {
    font-size: 0.94rem;
    color: #1C1917;
    line-height: 1.6;
}
div.stButton > button[kind="primary"] {
    background-color: #0F766E;
    border-color: #0F766E;
    color: #FFFFFF;
}
div.stButton > button[kind="primary"]:hover {
    background-color: #115E59;
    border-color: #115E59;
    color: #FFFFFF;
}
</style>
"""


def _file_mtime(path: Path) -> float:
    return path.stat().st_mtime if path.exists() else 0.0


@st.cache_data(show_spinner=False)
def _cached_stopwords(path_str: str, _mtime: float) -> frozenset[str]:
    return load_stopwords(path_str)


@st.cache_data(show_spinner=False)
def _cached_kbbi(path_str: str, _mtime: float) -> dict[str, str]:
    return load_kbbi_nonstandard(path_str)


def _render_findings_list(
    items: Sequence[tuple[str, str]],
    empty_message: str,
) -> None:
    if not items:
        st.success(empty_message)
        return

    cards_html = []
    for meta, body in items:
        safe_meta = html.escape(meta, quote=True)
        safe_body = html.escape(body, quote=True)
        cards_html.append(
            '<div class="sl-finding-card">'
            f'<div class="sl-finding-meta">{safe_meta}</div>'
            f'<div class="sl-finding-body">{safe_body}</div>'
            "</div>"
        )
    st.markdown("".join(cards_html), unsafe_allow_html=True)


def main() -> None:
    st.set_page_config(
        page_title="SuntingLokal",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(APP_THEME_CSS + HIGHLIGHTER_CSS, unsafe_allow_html=True)

    try:
        stopwords = _cached_stopwords(
            str(DEFAULT_STOPWORDS_PATH),
            _file_mtime(DEFAULT_STOPWORDS_PATH),
        )
        kbbi_map = _cached_kbbi(
            str(DEFAULT_KBBI_PATH),
            _file_mtime(DEFAULT_KBBI_PATH),
        )
    except SuntingLokalError as exc:
        st.error(f"Gagal memuat kamus lokal: {exc}")
        st.stop()

    with st.sidebar:
        st.subheader("Pengaturan Aturan")
        max_sentence_words = st.number_input(
            "Batas kata per kalimat",
            min_value=5,
            max_value=100,
            value=DEFAULT_MAX_SENTENCE_WORDS,
            step=1,
            help="Kalimat dengan jumlah kata melebihi angka ini akan ditandai.",
        )
        max_paragraph_words = st.number_input(
            "Batas kata per paragraf",
            min_value=20,
            max_value=500,
            value=DEFAULT_MAX_PARAGRAPH_WORDS,
            step=5,
            help="Paragraf dengan jumlah kata melebihi angka ini akan ditandai.",
        )
        min_word_repetition = st.number_input(
            "Minimal pengulangan kata per paragraf",
            min_value=2,
            max_value=20,
            value=DEFAULT_MIN_WORD_REPETITION,
            step=1,
            help="Kata konten yang muncul minimal sebanyak ini dalam satu paragraf akan ditandai.",
        )

        st.divider()
        st.caption("Kamus Aktif")
        st.write(f"Kata tidak baku KBBI: **{len(kbbi_map)}** entri")
        st.write(f"Stopwords bahasa Indonesia: **{len(stopwords)}** kata")
        st.divider()
        st.caption(
            "100% lokal di perangkat ini. File asli tidak pernah diubah atau dikirim ke internet."
        )

    current_config = AnalysisConfig(
        max_sentence_words=int(max_sentence_words),
        max_paragraph_words=int(max_paragraph_words),
        min_word_repetition=int(min_word_repetition),
    )

    st.markdown(
        '<h1 class="sl-header-title">SuntingLokal</h1>'
        '<p class="sl-header-subtitle">'
        "Alat bantu swasunting objektif bahasa Indonesia berbasis lokal untuk naskah non-fiksi."
        "</p>",
        unsafe_allow_html=True,
    )

    tab_paste, tab_upload = st.tabs(["Tempel Teks", "Unggah File"])

    with tab_paste:
        pasted_text = st.text_area(
            "Tempel draf naskah di sini",
            height=220,
            placeholder="Tempel artikel, esai, atau draf tulisan Anda di sini...",
            label_visibility="collapsed",
        )
        if st.button("Analisis Naskah", type="primary", key="btn_analyze_paste"):
            try:
                result = analyze_text(
                    pasted_text,
                    config=current_config,
                    stopwords=stopwords,
                    kbbi_map=kbbi_map,
                )
                st.session_state["analysis_result"] = result
                st.session_state["analysis_source"] = "Teks tempel langsung"
                st.session_state["analysis_error"] = None
            except SuntingLokalError as exc:
                st.session_state["analysis_error"] = str(exc)

    with tab_upload:
        uploaded_file = st.file_uploader(
            "Unggah file naskah (.txt, .md, atau .docx, maksimal 5 MB)",
            type=["txt", "md", "docx"],
        )
        if st.button("Analisis Naskah", type="primary", key="btn_analyze_upload"):
            if uploaded_file is None:
                st.session_state["analysis_error"] = (
                    "Belum ada file yang dipilih. Unggah file .txt, .md, atau .docx terlebih dahulu."
                )
            else:
                try:
                    raw_text = read_file_bytes(
                        uploaded_file.name,
                        uploaded_file.getvalue(),
                    )
                    result = analyze_text(
                        raw_text,
                        config=current_config,
                        stopwords=stopwords,
                        kbbi_map=kbbi_map,
                    )
                    st.session_state["analysis_result"] = result
                    st.session_state["analysis_source"] = uploaded_file.name
                    st.session_state["analysis_error"] = None
                except SuntingLokalError as exc:
                    st.session_state["analysis_error"] = str(exc)

    error_message = st.session_state.get("analysis_error")
    if error_message:
        st.warning(error_message)

    result: AnalysisResult | None = st.session_state.get("analysis_result")
    if result is None:
        st.markdown(
            '<div class="sl-empty-state">'
            "<strong>Cara memulai:</strong> Tempel draf pada tab <em>Tempel Teks</em> atau pilih file pada tab <em>Unggah File</em>, lalu tekan <strong>Analisis Naskah</strong>.<br>"
            "<strong>Format didukung:</strong> <code>.txt</code> (UTF-8), <code>.md</code> (UTF-8), dan <code>.docx</code> hingga 5 MB."
            "</div>",
            unsafe_allow_html=True,
        )
        return

    st.divider()

    source_label = st.session_state.get("analysis_source", "Naskah")
    st.caption(f"Hasil analisis untuk: {source_label}")

    if result.config != current_config:
        st.info(
            "Pengaturan ambang batas di panel samping berubah. "
            "Tekan tombol Analisis Naskah untuk memperbarui hasil deteksi."
        )

    stats = result.stats
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Total Kata", f"{stats.word_count:,}".replace(",", "."))
    col2.metric("Kalimat", f"{stats.sentence_count:,}".replace(",", "."))
    col3.metric("Paragraf", f"{stats.paragraph_count:,}".replace(",", "."))
    col4.metric("Rata-rata Kata/Kalimat", f"{stats.avg_words_per_sentence:.2f}")
    col5.metric("Waktu Baca", f"{stats.reading_time_minutes} mnt")

    st.caption(
        f"Karakter: {stats.char_count_with_spaces:,} dengan spasi | "
        f"{stats.char_count_without_spaces:,} tanpa spasi".replace(",", ".")
    )

    tab_preview, tab_kbbi, tab_structure, tab_repetition = st.tabs(
        [
            "Pratinjau Sorotan",
            f"Kata Tidak Baku ({len(result.nonstandard_words)})",
            f"Kalimat & Paragraf ({len(result.long_sentences) + len(result.dense_paragraphs)})",
            f"Pengulangan Kata ({len(result.word_repetitions)})",
        ]
    )

    with tab_preview:
        st.markdown(render_highlight_legend_html(), unsafe_allow_html=True)
        f_col1, f_col2, f_col3 = st.columns(3)
        show_long = f_col1.checkbox("Sorot kalimat panjang", value=True)
        show_kbbi = f_col2.checkbox("Sorot kata tidak baku", value=True)
        show_repeat = f_col3.checkbox("Sorot kata berulang", value=True)

        highlighted_html = render_highlighted_html(
            result=result,
            show_long_sentences=show_long,
            show_nonstandard=show_kbbi,
            show_repetitions=show_repeat,
        )
        st.markdown(highlighted_html, unsafe_allow_html=True)

    with tab_kbbi:
        if not result.nonstandard_words:
            st.success(
                "Tidak ditemukan kata tidak baku berdasarkan kamus KBBI lokal yang aktif."
            )
        else:
            table_rows = [
                {
                    "Kata Ditemukan": item.word,
                    "Saran Baku KBBI": item.suggestion,
                    "Jumlah Kemunculan": item.count,
                }
                for item in result.nonstandard_words
            ]
            st.dataframe(table_rows, hide_index=True)

    with tab_structure:
        st.subheader(f"Kalimat Panjang (> {result.config.max_sentence_words} kata)")
        long_items = [
            (
                f"Paragraf {item.paragraph_index}, Kalimat {item.sentence_index} ({item.word_count} kata)",
                item.text,
            )
            for item in result.long_sentences
        ]
        _render_findings_list(
            long_items,
            f"Semua kalimat berada dalam batas maksimal {result.config.max_sentence_words} kata.",
        )

        st.subheader(f"Paragraf Padat (> {result.config.max_paragraph_words} kata)")
        dense_items = [
            (
                f"Paragraf {item.paragraph_index} ({item.word_count} kata)",
                item.snippet,
            )
            for item in result.dense_paragraphs
        ]
        _render_findings_list(
            dense_items,
            f"Semua paragraf berada dalam batas maksimal {result.config.max_paragraph_words} kata.",
        )

    with tab_repetition:
        repetition_items = [
            (
                f"Paragraf {item.paragraph_index} | "
                + ", ".join(f"{rw.word} ({rw.count}x)" for rw in item.repeated_words),
                item.snippet,
            )
            for item in result.word_repetitions
        ]
        _render_findings_list(
            repetition_items,
            f"Tidak ada pengulangan kata konten minimal {result.config.min_word_repetition} kali dalam satu paragraf.",
        )


if __name__ == "__main__":
    main()