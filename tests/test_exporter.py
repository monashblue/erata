from __future__ import annotations

import unittest

from core.engine import analyze_document
from core.exporter import (
    build_content_disposition,
    export_audit_report_md,
    export_to_docx,
    export_to_text_bytes,
    sanitize_export_filename,
)
from core.reader import EmptyInputError, read_file_bytes


def _empty_bound_forms() -> dict[str, object]:
    return {
        "explicit_pairs": {},
        "safe_prefixes": (),
        "blocked_followers": frozenset(),
    }


def _empty_di_ke_rules() -> dict[str, object]:
    return {
        "attached_prepositions": {},
        "separated_passive_verbs": frozenset(),
        "kan_noun_exceptions": frozenset(),
    }


class TestExporter(unittest.TestCase):
    def test_sanitize_export_filename_blocks_traversal_and_illegal_chars(self) -> None:
        self.assertEqual(
            sanitize_export_filename("../../rahasia.docx", ".docx"),
            "rahasia-suntingan.docx",
        )
        self.assertEqual(
            sanitize_export_filename(r"C:\Users\penulis\draf:final*v1?.md", ".md"),
            "draf-final-v1-suntingan.md",
        )
        self.assertEqual(
            sanitize_export_filename("   ", ".txt"),
            "naskah-suntingan.txt",
        )
        self.assertEqual(
            sanitize_export_filename("CON.docx", ".docx"),
            "naskah-suntingan.docx",
        )
        self.assertEqual(
            sanitize_export_filename("esai-suntingan.docx", ".docx"),
            "esai-suntingan.docx",
        )

    def test_sanitize_export_filename_limits_length(self) -> None:
        long_name = "a" * 150 + ".txt"
        result = sanitize_export_filename(long_name, ".txt")
        self.assertTrue(result.endswith("-suntingan.txt"))
        self.assertLessEqual(len(result), 95)

    def test_build_content_disposition_supports_utf8(self) -> None:
        header = build_content_disposition("draf-éjaan-suntingan.docx")
        self.assertIn('attachment; filename="draf-jaan-suntingan.docx"', header)
        self.assertIn("filename*=UTF-8''draf-%C3%A9jaan-suntingan.docx", header)

    def test_export_to_docx_round_trip_with_reader(self) -> None:
        source_text = (
            "# Bab Satu\n\n"
            "## Subbab Pembuka\n\n"
            "Ini paragraf pertama yang sudah disunting rapi.\n\n\n"
            "Ini paragraf kedua setelah baris kosong ganda."
        )
        docx_bytes = export_to_docx(source_text, title="Draf Uji")
        self.assertTrue(docx_bytes.startswith(b"PK"))

        parsed_text = read_file_bytes("hasil.docx", docx_bytes)
        expected = (
            "Bab Satu\n\n"
            "Subbab Pembuka\n\n"
            "Ini paragraf pertama yang sudah disunting rapi.\n\n"
            "Ini paragraf kedua setelah baris kosong ganda."
        )
        self.assertEqual(parsed_text, expected)

    def test_export_to_docx_rejects_empty_text(self) -> None:
        with self.assertRaises(EmptyInputError):
            export_to_docx("   \n\n\t  ")

    def test_export_to_text_bytes_normalizes_newlines_and_rejects_empty(self) -> None:
        exported = export_to_text_bytes("\ufeffBaris satu.\r\nBaris dua.\rBaris tiga.")
        self.assertEqual(
            exported.decode("utf-8"),
            "Baris satu.\nBaris dua.\nBaris tiga.",
        )
        with self.assertRaises(EmptyInputError):
            export_to_text_bytes("   \r\n  ")

    def test_export_audit_report_md_contains_stats_and_issues(self) -> None:
        result = analyze_document(
            text="Aktifitas ini dilakukan  setiap pagi.",
            stopwords=frozenset(),
            kbbi_map={"aktifitas": "aktivitas"},
            bound_forms=_empty_bound_forms(),
            di_ke_rules=_empty_di_ke_rules(),
            redundant_phrases={},
            user_dictionary={},
            whitelist=frozenset(),
        )
        report_bytes = export_audit_report_md(result, source_filename="esai.docx")
        report_md = report_bytes.decode("utf-8")

        self.assertIn("# Laporan Audit Naskah (SuntingLokal v2.0)", report_md)
        self.assertIn("esai.docx", report_md)
        self.assertIn("`Aktifitas`", report_md)
        self.assertIn("`Aktivitas`", report_md)
        self.assertIn("Sebelum:", report_md)
        self.assertIn("Sesudah:", report_md)

    def test_export_audit_report_md_clean_document(self) -> None:
        result = analyze_document(
            text="Kalimat ini bersih dan singkat.",
            stopwords=frozenset(),
            kbbi_map={},
            bound_forms=_empty_bound_forms(),
            di_ke_rules=_empty_di_ke_rules(),
            redundant_phrases={},
            user_dictionary={},
            whitelist=frozenset(),
        )
        report_md = export_audit_report_md(result).decode("utf-8")
        self.assertIn("Teks langsung", report_md)
        self.assertIn("Tidak ada temuan berdasarkan aturan aktif saat ini.", report_md)


if __name__ == "__main__":
    unittest.main()