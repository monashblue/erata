from __future__ import annotations

import io
import re
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from core.analyzer import (
    AnalysisConfig,
    NonStandardWordFinding,
    RepeatedWord,
    analyze_text,
    calculate_basic_stats,
    detect_dense_paragraphs,
    detect_long_sentences,
    detect_nonstandard_words,
    detect_word_repetitions,
    extract_words,
    split_paragraphs,
    split_sentences,
)
from core.highlighter import render_highlight_legend_html, render_highlighted_html
from core.reader import (
    MAX_FILE_SIZE_BYTES,
    EmptyInputError,
    FileReadError,
    InvalidConfigError,
    load_kbbi_nonstandard,
    load_stopwords,
    read_file_bytes,
    read_file_path,
)


class TestReaderAndDictionaries(unittest.TestCase):
    def test_read_txt_and_md_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir)

            txt_file = base / "draf.txt"
            txt_file.write_bytes(
                "\ufeffParagraf satu.\r\n\r\nParagraf dua.".encode("utf-8")
            )
            self.assertEqual(read_file_path(txt_file), "Paragraf satu.\n\nParagraf dua.")

            md_file = base / "artikel.md"
            md_file.write_text("# Judul\n\nIsi paragraf pertama.", encoding="utf-8")
            self.assertEqual(
                split_paragraphs(read_file_path(md_file)),
                ["# Judul", "Isi paragraf pertama."],
            )

    def test_read_docx_file_without_modifying_original(self) -> None:
        from docx import Document

        with tempfile.TemporaryDirectory() as tmp_dir:
            docx_file = Path(tmp_dir) / "naskah.docx"
            doc = Document()
            doc.add_paragraph("Paragraf pertama dari Word.")
            doc.add_paragraph("Paragraf kedua tetap terpisah.")
            doc.save(docx_file)

            original_bytes = docx_file.read_bytes()
            content = read_file_path(docx_file)

            self.assertEqual(
                split_paragraphs(content),
                ["Paragraf pertama dari Word.", "Paragraf kedua tetap terpisah."],
            )
            self.assertEqual(docx_file.read_bytes(), original_bytes)

    def test_default_data_files_integrity(self) -> None:
        stopwords = load_stopwords()
        kbbi_map = load_kbbi_nonstandard()

        self.assertGreater(len(stopwords), 100)
        self.assertIn("yang", stopwords)
        self.assertIn("dan", stopwords)

        self.assertGreaterEqual(len(kbbi_map), 100)
        for nonstandard, standard in kbbi_map.items():
            self.assertEqual(nonstandard, nonstandard.strip().lower())
            self.assertTrue(standard.strip())
            self.assertNotEqual(nonstandard, standard.lower())

    def test_json_dictionary_validation_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir)

            bad_stopwords = base / "bad_sw.json"
            bad_stopwords.write_text('{"yang": true}', encoding="utf-8")
            with self.assertRaises(FileReadError):
                load_stopwords(bad_stopwords)

            broken_stopwords = base / "broken_sw.json"
            broken_stopwords.write_text('["yang",', encoding="utf-8")
            with self.assertRaises(FileReadError):
                load_stopwords(broken_stopwords)

            bad_kbbi = base / "bad_kbbi.json"
            bad_kbbi.write_text('["analisa"]', encoding="utf-8")
            with self.assertRaises(FileReadError):
                load_kbbi_nonstandard(bad_kbbi)

            broken_kbbi = base / "broken_kbbi.json"
            broken_kbbi.write_text('{"analisa":', encoding="utf-8")
            with self.assertRaises(FileReadError):
                load_kbbi_nonstandard(broken_kbbi)

            with self.assertRaises(FileReadError):
                load_stopwords(base / "missing.json")
            with self.assertRaises(FileReadError):
                load_kbbi_nonstandard(base / "missing.json")


class TestCoreAnalysis(unittest.TestCase):
    def test_basic_stats_multi_paragraph(self) -> None:
        sample = (
            "Menulis non-fiksi membutuhkan latihan rutin. "
            "Kalimat pendek lebih mudah dicerna!\n\n"
            "Apakah draf ini sudah rapi? Mari kita periksa bersama."
        )
        stats = calculate_basic_stats(sample)
        self.assertEqual(stats.word_count, 19)
        self.assertEqual(stats.paragraph_count, 2)
        self.assertEqual(stats.sentence_count, 4)
        self.assertEqual(stats.avg_words_per_sentence, 4.75)
        self.assertEqual(stats.reading_time_minutes, 1)
        self.assertEqual(stats.char_count_with_spaces, len(sample))
        self.assertEqual(
            stats.char_count_without_spaces,
            len(re.sub(r"\s+", "", sample)),
        )

    def test_reading_time_rounds_up(self) -> None:
        text = " ".join(["kata"] * 201) + "."
        stats = calculate_basic_stats(text)
        self.assertEqual(stats.word_count, 201)
        self.assertEqual(stats.reading_time_minutes, 2)

    def test_split_sentences_ignores_abbreviations_and_decimals(self) -> None:
        paragraph = (
            "Dr. Budi, S.H. dan Prof. Sari dkk. membeli 3.5 kg buku seharga Rp. 50.000. "
            "Mereka mencatat No. 12 pada Hlm. 4!"
        )
        sentences = split_sentences(paragraph)
        self.assertEqual(len(sentences), 2)
        self.assertTrue(sentences[0].startswith("Dr. Budi, S.H."))
        self.assertTrue(sentences[1].startswith("Mereka mencatat No. 12"))

    def test_hyphenated_word_counted_as_one(self) -> None:
        words = extract_words("Tulisan bertele-tele dalam buku non-fiksi.")
        self.assertEqual(
            words,
            ["Tulisan", "bertele-tele", "dalam", "buku", "non-fiksi"],
        )

    def test_detect_long_sentences_and_dense_paragraphs(self) -> None:
        exact_sentence = " ".join(["kata"] * 25) + "."
        long_sentence = " ".join(["kalimat"] * 26) + "."
        long_findings = detect_long_sentences([exact_sentence, long_sentence], max_words=25)
        self.assertEqual(len(long_findings), 1)
        self.assertEqual(long_findings[0].paragraph_index, 2)
        self.assertEqual(long_findings[0].word_count, 26)

        exact_para = " ".join(["kata"] * 120) + "."
        dense_para = "Paragraf padat " + " ".join(["isi"] * 119) + "."
        dense_findings = detect_dense_paragraphs([exact_para, dense_para], max_words=120)
        self.assertEqual(len(dense_findings), 1)
        self.assertEqual(dense_findings[0].paragraph_index, 2)
        self.assertEqual(dense_findings[0].word_count, 121)

    def test_detect_word_repetitions_per_paragraph(self) -> None:
        paragraphs = [
            "Yang dan yang di yang ke 2025 2025 2025. Naskah ini membahas naskah lama.",
            "Ide, Ide, dan IDE dibahas. Ab ab ab. Riset riset riset riset.",
        ]
        findings = detect_word_repetitions(paragraphs, min_count=3)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].paragraph_index, 2)
        self.assertEqual(
            findings[0].repeated_words,
            (
                RepeatedWord(word="riset", count=4),
                RepeatedWord(word="ide", count=3),
            ),
        )

    def test_detect_nonstandard_words_whole_word_only(self) -> None:
        text = (
            "Analisa resiko bisnis itu bisa habis dalam sekejap. "
            "Praktek analisa harian wajib diperiksa ulang."
        )
        findings = detect_nonstandard_words(text)
        self.assertEqual(
            findings,
            [
                NonStandardWordFinding(word="analisa", suggestion="analisis", count=2),
                NonStandardWordFinding(word="praktek", suggestion="praktik", count=1),
                NonStandardWordFinding(word="resiko", suggestion="risiko", count=1),
            ],
        )

    def test_custom_config_changes_results_and_validates_bounds(self) -> None:
        text = "Kalimat pertama berisi enam kata saja. Penulis menulis artikel dengan fokus fokus."
        strict = analyze_text(
            text,
            config=AnalysisConfig(
                max_sentence_words=5,
                max_paragraph_words=10,
                min_word_repetition=2,
            ),
        )
        relaxed = analyze_text(
            text,
            config=AnalysisConfig(
                max_sentence_words=25,
                max_paragraph_words=120,
                min_word_repetition=3,
            ),
        )
        self.assertEqual(len(strict.long_sentences), 2)
        self.assertEqual(len(strict.dense_paragraphs), 1)
        self.assertEqual(len(strict.word_repetitions), 1)
        self.assertEqual(len(relaxed.long_sentences), 0)
        self.assertEqual(len(relaxed.dense_paragraphs), 0)
        self.assertEqual(len(relaxed.word_repetitions), 0)

        with self.assertRaises(InvalidConfigError):
            AnalysisConfig(max_sentence_words=0)
        with self.assertRaises(InvalidConfigError):
            AnalysisConfig(max_paragraph_words=0)
        with self.assertRaises(InvalidConfigError):
            AnalysisConfig(min_word_repetition=1)


class TestHighlighterAndSecurity(unittest.TestCase):
    def test_highlighter_escapes_html_and_xss_payloads(self) -> None:
        malicious = (
            '<script>alert("xss")</script> '
            '<img src=x onerror="alert(1)"> & <b>analisa</b> < 5.'
        )
        result = analyze_text(malicious)
        rendered = render_highlighted_html(result)

        self.assertNotIn("<script>", rendered)
        self.assertNotIn("<img", rendered)
        self.assertNotIn("<b>", rendered)
        self.assertIn("&lt;script&gt;", rendered)
        self.assertIn("&lt;img", rendered)
        self.assertIn("&amp;", rendered)
        self.assertIn("sl-nonstandard", rendered)

    def test_highlighter_filters_overlap_and_duplicate_sentences(self) -> None:
        text = (
            "Analisa analisa analisa ini sengaja dibuat panjang melewati batas lima kata. "
            "Analisa analisa analisa ini sengaja dibuat panjang melewati batas lima kata."
        )
        result = analyze_text(
            text,
            config=AnalysisConfig(
                max_sentence_words=5,
                max_paragraph_words=120,
                min_word_repetition=3,
            ),
        )
        all_on = render_highlighted_html(result, True, True, True)
        self.assertEqual(all_on.count("sl-long-sentence"), 2)
        self.assertIn("sl-both", all_on)

        only_kbbi = render_highlighted_html(result, False, True, False)
        self.assertNotIn("sl-long-sentence", only_kbbi)
        self.assertIn("sl-nonstandard", only_kbbi)
        self.assertNotIn("sl-both", only_kbbi)

        all_off = render_highlighted_html(result, False, False, False)
        self.assertNotIn("sl-long-sentence", all_off)
        self.assertNotIn("<mark", all_off)
        self.assertIn("sl-legend", render_highlight_legend_html())


class TestEdgeCasesAndPerformance(unittest.TestCase):
    def test_empty_and_whitespace_inputs(self) -> None:
        for empty_sample in ("", " ", "\n\n\t  \r\n", "\ufeff   "):
            with self.assertRaises(EmptyInputError):
                analyze_text(empty_sample)

    def test_symbol_and_emoji_only_text_does_not_crash(self) -> None:
        symbol_text = "!!! ??? --- @@@ ###\n\n😀 🔥 ✨ < > &"
        result = analyze_text(symbol_text)
        self.assertEqual(result.stats.word_count, 0)
        self.assertEqual(result.stats.sentence_count, 0)
        self.assertEqual(result.stats.paragraph_count, 2)
        self.assertEqual(result.stats.avg_words_per_sentence, 0.0)
        self.assertEqual(result.stats.reading_time_minutes, 0)
        self.assertEqual(len(result.long_sentences), 0)
        self.assertEqual(len(result.dense_paragraphs), 0)
        self.assertEqual(len(result.word_repetitions), 0)
        self.assertEqual(len(result.nonstandard_words), 0)

        rendered = render_highlighted_html(result)
        self.assertIn("&lt; &gt; &amp;", rendered)
        self.assertIn("!!! ??? ---", rendered)

    def test_markdown_horizontal_rule_and_text_without_punctuation(self) -> None:
        text = "Judul Tanpa Titik\n\n---\n\nIsi paragraf tanpa tanda titik di akhir"
        result = analyze_text(text)
        self.assertEqual(result.stats.paragraph_count, 3)
        self.assertEqual(result.stats.sentence_count, 2)
        self.assertEqual(result.stats.word_count, 10)

    def test_nul_bytes_and_consecutive_abbreviations(self) -> None:
        text = "Dr.\x00 Prof. Budi, S.H. dkk. mencatat hasil analisa 2.5 persen."
        result = analyze_text(text)
        self.assertEqual(result.stats.sentence_count, 1)
        self.assertEqual(len(result.nonstandard_words), 1)
        rendered = render_highlighted_html(result)
        self.assertNotIn("\x00", rendered)

    def test_corrupted_invalid_and_boundary_files(self) -> None:
        from docx import Document

        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir)

            with self.assertRaises(FileReadError):
                read_file_path(base)

            no_ext = base / "naskah"
            no_ext.write_text("Halo", encoding="utf-8")
            with self.assertRaises(FileReadError):
                read_file_path(no_ext)

            pdf_file = base / "naskah.pdf"
            pdf_file.write_bytes(b"%PDF-1.4")
            with self.assertRaises(FileReadError):
                read_file_path(pdf_file)

            non_utf8 = base / "latin1.txt"
            non_utf8.write_bytes(b"Naskah caf\xe9 \xff\xfe")
            with self.assertRaises(FileReadError):
                read_file_path(non_utf8)

            blank_txt = base / "spasi.txt"
            blank_txt.write_text("   \n\t  ", encoding="utf-8")
            with self.assertRaises(EmptyInputError):
                read_file_path(blank_txt)

            empty_docx = base / "kosong.docx"
            doc = Document()
            doc.add_paragraph("   ")
            doc.save(empty_docx)
            with self.assertRaises(EmptyInputError):
                read_file_path(empty_docx)

            fake_zip_buf = io.BytesIO()
            with zipfile.ZipFile(fake_zip_buf, "w") as zf:
                zf.writestr("hello.txt", "bukan dokumen word")
            with self.assertRaises(FileReadError):
                read_file_bytes("palsu.docx", fake_zip_buf.getvalue())

            with self.assertRaises(FileReadError):
                read_file_bytes("rusak.docx", b"bukan zip sama sekali")

            exact_max = b"a" * MAX_FILE_SIZE_BYTES
            self.assertEqual(len(read_file_bytes("tepat.txt", exact_max)), MAX_FILE_SIZE_BYTES)
            with self.assertRaises(FileReadError):
                read_file_bytes("kelebihan.txt", b"a" * (MAX_FILE_SIZE_BYTES + 1))

    def test_full_pipeline_3000_words_under_two_seconds(self) -> None:
        sentence = "Penulis melakukan analisa resiko naskah non-fiksi agar mudah dibaca umum."
        paragraph = " ".join([sentence] * 10)
        document = "\n\n".join([paragraph] * 30)

        start = time.perf_counter()
        result = analyze_text(document)
        rendered = render_highlighted_html(result)
        elapsed = time.perf_counter() - start

        self.assertEqual(result.stats.word_count, 3000)
        self.assertTrue(rendered.startswith('<div class="sl-preview">'))
        self.assertLess(elapsed, 2.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)