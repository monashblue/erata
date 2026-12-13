from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core.models import (
    assign_issue_ids,
    iter_paragraph_spans,
    preserve_case,
)
from core.reader import (
    InvalidConfigError,
    load_user_dictionary,
    load_user_whitelist,
    save_user_dictionary,
    save_user_whitelist,
)
from core.rules_lexical import detect_lexical_issues
from core.rules_mechanical import detect_mechanical_issues


class TestModelsAndUserStorage(unittest.TestCase):
    def test_paragraph_spans_match_exact_slices(self) -> None:
        text = "  Paragraf pertama.\n\nParagraf kedua.\nBaris ketiga."
        spans = iter_paragraph_spans(text)

        self.assertEqual(len(spans), 3)
        for span in spans:
            self.assertEqual(text[span.start : span.end], span.text)
        self.assertEqual([s.index for s in spans], [1, 2, 3])

    def test_preserve_case_variants(self) -> None:
        self.assertEqual(preserve_case("aktifitas", "aktivitas"), "aktivitas")
        self.assertEqual(preserve_case("Aktifitas", "aktivitas"), "Aktivitas")
        self.assertEqual(preserve_case("AKTIFITAS", "aktivitas"), "AKTIVITAS")
        self.assertEqual(preserve_case("jum'at", "Jumat"), "Jumat")
        self.assertEqual(preserve_case("JUM'AT", "Jumat"), "JUMAT")
        self.assertEqual(preserve_case("Non Fiksi", "nonfiksi"), "Nonfiksi")
        self.assertEqual(preserve_case("A", "sebuah"), "Sebuah")

    def test_user_whitelist_and_dictionary_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            wl_path = Path(tmpdir) / "user_whitelist.json"
            dict_path = Path(tmpdir) / "user_dictionary.json"

            self.assertEqual(load_user_whitelist(wl_path), frozenset())
            self.assertEqual(load_user_dictionary(dict_path), {})

            saved_wl = save_user_whitelist(["SuntingLokal", "  Jum’at ", "suntinglokal"], wl_path)
            self.assertEqual(saved_wl, ["jum'at", "suntinglokal"])
            self.assertEqual(load_user_whitelist(wl_path), frozenset({"jum'at", "suntinglokal"}))

            saved_dict = save_user_dictionary({"Koding": "pengodean", "Jum’at": "Jumat"}, dict_path)
            self.assertEqual(saved_dict, {"jum'at": "Jumat", "koding": "pengodean"})
            self.assertEqual(load_user_dictionary(dict_path), saved_dict)

            with self.assertRaises(InvalidConfigError):
                save_user_dictionary({"sama": "Sama"}, dict_path)


class TestMechanicalRules(unittest.TestCase):
    def test_spacing_and_punctuation_rules_with_safe_offsets(self) -> None:
        text = "Halo  dunia , ini ( contoh) bagus.Namun,perlu spasi."
        issues = assign_issue_ids(detect_mechanical_issues(text))

        rule_ids = {item.rule_id for item in issues}
        self.assertIn("mech_double_space", rule_ids)
        self.assertIn("mech_space_before_punct", rule_ids)
        self.assertIn("mech_space_after_open_punct", rule_ids)
        self.assertIn("mech_missing_space_after_punct", rule_ids)

        for item in issues:
            self.assertEqual(text[item.start : item.end], item.original)
            self.assertTrue(item.id.startswith("iss-"))

    def test_false_positive_protections(self) -> None:
        text = (
            "Format .docx dan .txt aman. Kalau begitu ... baiklah.\n"
            "Kunjungi [https://contoh.id](https://contoh.id) atau kirim ke nama@domain.com ya.\n"
            "Hadir Dr. budi dan Prof. ani serta lulusan M.Pd. baru.\n"
            "Pengguna macOS dan iPhone merasa nyaman dengan nilai 3,5."
        )
        issues = detect_mechanical_issues(text)
        self.assertEqual(issues, [])

    def test_unmatched_pairs_and_capitalization(self) -> None:
        text = 'kalimat pertama (tanpa tutup. kedua belum kapital dan "petik ganjil.'
        issues = detect_mechanical_issues(text)

        unmatched = [i for i in issues if i.rule_id == "mech_unmatched_pair"]
        caps = [i for i in issues if i.rule_id == "mech_sentence_cap"]

        self.assertEqual(len(unmatched), 2)
        self.assertTrue(all(not i.replacement_safe and i.suggestion is None for i in unmatched))
        self.assertEqual([i.original for i in caps], ["kalimat", "kedua"])
        self.assertEqual([i.suggestion for i in caps], ["Kalimat", "Kedua"])


class TestLexicalRules(unittest.TestCase):
    def test_kbbi_curly_apostrophe_case_and_whitelist(self) -> None:
        text = "Aktifitas pada hari Jum’at sangat padat, termasuk AKTIFITAS rapat."
        kbbi = {"aktifitas": "aktivitas", "jum'at": "Jumat"}

        issues = detect_lexical_issues(text, kbbi_map=kbbi)
        self.assertEqual(len(issues), 3)
        self.assertEqual(
            [(i.original, i.suggestion) for i in issues],
            [
                ("Aktifitas", "Aktivitas"),
                ("Jum’at", "Jumat"),
                ("AKTIFITAS", "AKTIVITAS"),
            ],
        )
        for item in issues:
            self.assertEqual(text[item.start : item.end], item.original)

        whitelisted = detect_lexical_issues(text, kbbi_map=kbbi, whitelist={"aktifitas"})
        self.assertEqual([i.original for i in whitelisted], ["Jum’at"])

    def test_user_dictionary_overrides_kbbi_and_supports_phrases(self) -> None:
        text = "Aktifitas di rumah sakit ini perlu analisa cepat."
        kbbi = {"aktifitas": "aktivitas", "analisa": "analisis"}
        user_dict = {
            "aktifitas": "kegiatan",
            "di rumah sakit": "di fasilitas kesehatan",
        }

        issues = assign_issue_ids(
            detect_lexical_issues(text, kbbi_map=kbbi, user_dictionary=user_dict)
        )
        mapping = {i.original: (i.suggestion, i.rule_id) for i in issues}

        self.assertEqual(mapping["Aktifitas"], ("Kegiatan", "user_custom_dict"))
        self.assertEqual(
            mapping["di rumah sakit"],
            ("di fasilitas kesehatan", "user_custom_dict"),
        )
        self.assertEqual(mapping["analisa"], ("analisis", "kbbi_nonstandard"))


if __name__ == "__main__":
    unittest.main()