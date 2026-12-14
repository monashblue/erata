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
    calculate_basic_stats,
    extract_words,
    split_paragraphs,
    split_sentences,
)
from core.engine import analyze_document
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

    def test_style_thresholds_are_exclusive_upper_bounds(self) -> None:
        exact_sentence = " ".join(["kata"] * 25) + "."
        long_sentence = " ".join(["kalimat"] * 26) + "."
        config = AnalysisConfig(max_sentence_words=25, max_paragraph_words=120)
        result = analyze_document(f"{exact_sentence}\n{long_sentence}", config=config)
        long_items = [i for i in result.issues if i.rule_id == "style_long_sentence"]
        self.assertEqual(len(long_items), 1)
        self.assertEqual(long_items[0].paragraph_index, 2)

        exact_para = " ".join(["kata"] * 120) + "."
        dense_para = "Paragraf padat " + " ".join(["isi"] * 119) + "."
        result = analyze_document(f"{exact_para}\n{dense_para}", config=config)
        dense_items = [i for i in result.issues if i.rule_id == "style_dense_paragraph"]
        self.assertEqual(len(dense_items), 1)
        self.assertEqual(dense_items[0].paragraph_index, 2)

    def test_word_repetition_is_per_paragraph_and_skips_stopwords(self) -> None:
        text = (
            "Yang dan yang di yang ke 2025 2025 2025. Naskah ini membahas naskah lama.\n"
            "Ide, Ide, dan IDE dibahas. Ab ab ab. Riset riset riset riset."
        )
        result = analyze_document(text, config=AnalysisConfig(min_word_repetition=3, min_repetition_word_length=3))
        items = [i for i in result.issues if i.rule_id == "style_word_repetition"]
        self.assertTrue(items)
        self.assertTrue(all(i.paragraph_index == 2 for i in items))
        words = {i.original.lower() for i in items}
        self.assertEqual(words, {"ide", "riset"})

    def test_nonstandard_words_whole_word_only(self) -> None:
        text = (
            "Analisa resiko bisnis itu bisa habis dalam sekejap. "
            "Praktek analisa harian wajib diperiksa ulang."
        )
        result = analyze_document(text)
        found = sorted(
            (i.original.lower(), i.suggestion.lower())
            for i in result.issues
            if i.rule_id == "kbbi_nonstandard"
        )
        self.assertEqual(
            found,
            [
                ("analisa", "analisis"),
                ("analisa", "analisis"),
                ("praktek", "praktik"),
                ("resiko", "risiko"),
            ],
        )

    def test_custom_config_changes_results_and_validates_bounds(self) -> None:
        text = "Kalimat pertama berisi enam kata saja. Penulis menulis artikel dengan fokus fokus."
        strict = analyze_document(
            text,
            config=AnalysisConfig(
                max_sentence_words=5,
                max_paragraph_words=10,
                min_word_repetition=2,
            ),
        )
        relaxed = analyze_document(
            text,
            config=AnalysisConfig(
                max_sentence_words=25,
                max_paragraph_words=120,
                min_word_repetition=3,
            ),
        )

        def count(result, rule_id):
            return len([i for i in result.issues if i.rule_id == rule_id])

        self.assertEqual(count(strict, "style_long_sentence"), 2)
        self.assertEqual(count(strict, "style_dense_paragraph"), 1)
        self.assertGreaterEqual(count(strict, "style_word_repetition"), 1)
        self.assertEqual(count(relaxed, "style_long_sentence"), 0)
        self.assertEqual(count(relaxed, "style_dense_paragraph"), 0)
        self.assertEqual(count(relaxed, "style_word_repetition"), 0)

        with self.assertRaises(InvalidConfigError):
            AnalysisConfig(max_sentence_words=0)
        with self.assertRaises(InvalidConfigError):
            AnalysisConfig(max_paragraph_words=0)
        with self.assertRaises(InvalidConfigError):
            AnalysisConfig(min_word_repetition=1)


class TestEdgeCasesAndPerformance(unittest.TestCase):
    def test_empty_and_whitespace_inputs(self) -> None:
        for empty_sample in ("", " ", "\n\n\t  \r\n", "\ufeff   "):
            with self.assertRaises(EmptyInputError):
                analyze_document(empty_sample)

    def test_symbol_and_emoji_only_text_does_not_crash(self) -> None:
        symbol_text = "!!! ??? --- @@@ ###\n\n😀 🔥 ✨ < > &"
        stats = calculate_basic_stats(symbol_text)
        self.assertEqual(stats.word_count, 0)
        self.assertEqual(stats.sentence_count, 0)
        self.assertEqual(stats.paragraph_count, 2)
        self.assertEqual(stats.avg_words_per_sentence, 0.0)
        self.assertEqual(stats.reading_time_minutes, 0)
        result = analyze_document(symbol_text)
        self.assertFalse([i for i in result.issues if i.category in {"kbbi", "gaya"}])


    def test_markdown_horizontal_rule_and_text_without_punctuation(self) -> None:
        text = "Judul Tanpa Titik\n\n---\n\nIsi paragraf tanpa tanda titik di akhir"
        stats = calculate_basic_stats(text)
        self.assertEqual(stats.paragraph_count, 3)
        self.assertEqual(stats.sentence_count, 2)
        self.assertEqual(stats.word_count, 10)

    def test_nul_bytes_and_consecutive_abbreviations(self) -> None:
        text = "Dr.\x00 Prof. Budi, S.H. dkk. mencatat hasil analisa 2.5 persen."
        result = analyze_document(text)
        self.assertEqual(result.stats.sentence_count, 1)
        self.assertEqual(
            len([i for i in result.issues if i.rule_id == "kbbi_nonstandard"]), 1
        )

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
        result = analyze_document(document)
        elapsed = time.perf_counter() - start

        self.assertEqual(result.stats.word_count, 3000)
        self.assertLess(elapsed, 2.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)