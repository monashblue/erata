from __future__ import annotations

import time
import unittest

from core.analyzer import AnalysisConfig
from core.engine import analyze_document, apply_issue_to_text
from core.models import CONFIDENCE_REVIEW
from core.reader import (
    load_bound_forms,
    load_di_ke_rules,
    load_redundant_phrases,
)
from core.rules_eyd import (
    detect_bound_form_issues,
    detect_di_ke_issues,
    detect_redundant_phrase_issues,
)


class TestEydRules(unittest.TestCase):
    def setUp(self) -> None:
        self.bound_forms = load_bound_forms()
        self.di_ke_rules = load_di_ke_rules()
        self.redundant_phrases = load_redundant_phrases()

    def test_bound_forms_explicit_prefix_and_capital_protection(self) -> None:
        text = (
            "Buku Non Fiksi dan riset pasca sarjana membahas studi non akademik, "
            "produk non-Indonesia, serta warga non ASN. "
            "Tuhan Yang Maha Esa selalu melindungi."
        )
        issues = detect_bound_form_issues(text, self.bound_forms)
        found = {i.original: i.suggestion for i in issues}

        self.assertEqual(found.get("Non Fiksi"), "Nonfiksi")
        self.assertEqual(found.get("pasca sarjana"), "pascasarjana")
        self.assertEqual(found.get("non akademik"), "nonakademik")
        self.assertEqual(found.get("non ASN"), "non-ASN")
        self.assertNotIn("non-Indonesia", found)
        self.assertNotIn("Maha Esa", found)

        for item in issues:
            self.assertEqual(text[item.start : item.end], item.original)

    def test_di_ke_detection_and_false_positive_guards(self) -> None:
        text = (
            "Naskah ini di tulis dirumah lalu dikirim kekantor dan di arsipkan. "
            "Dia keluar dari rumah di Pekan untuk membawa ikan di pendidikan."
        )
        issues = detect_di_ke_issues(text, self.di_ke_rules)
        found = {i.original: i.suggestion for i in issues}

        self.assertEqual(found.get("di tulis"), "ditulis")
        self.assertEqual(found.get("dirumah"), "di rumah")
        self.assertEqual(found.get("kekantor"), "ke kantor")
        self.assertEqual(found.get("di arsipkan"), "diarsipkan")

        self.assertNotIn("keluar", found)
        self.assertNotIn("di Pekan", found)
        self.assertNotIn("di pendidikan", found)
        self.assertTrue(
            all(
                item.confidence == CONFIDENCE_REVIEW and not item.replacement_safe
                for item in issues
            )
        )

    def test_redundant_phrases_and_whitelist(self) -> None:
        text = "Kita belajar agar supaya paham, dan pada dasarnya ini demi untuk masa depan."
        issues = detect_redundant_phrase_issues(text, self.redundant_phrases)
        found = {i.original: i.suggestion for i in issues}

        self.assertEqual(found.get("agar supaya"), "agar")
        self.assertIn("pada dasarnya", found)
        self.assertIsNone(found["pada dasarnya"])
        self.assertEqual(found.get("demi untuk"), "demi")

        filtered = detect_redundant_phrase_issues(
            text,
            self.redundant_phrases,
            whitelist={"pada dasarnya"},
        )
        self.assertNotIn("pada dasarnya", {i.original for i in filtered})


class TestUnifiedEngineV2(unittest.TestCase):
    def test_analyze_document_full_pipeline_and_apply_replacement(self) -> None:
        text = (
            "Aktifitas menulis  buku non fiksi dirumah harus di lakukan agar supaya "
            "hasilnya rapi.\n\n"
            "Buku panduan menulis buku membuat penulis buku memahami struktur buku."
        )
        result = analyze_document(
            text,
            config=AnalysisConfig(min_word_repetition=3),
            user_dictionary={},
            whitelist=frozenset(),
        )

        self.assertEqual(result.text, text)
        self.assertGreaterEqual(result.summary["total"], 6)
        self.assertGreater(result.summary["ejaan_mekanis"], 0)
        self.assertGreater(result.summary["eyd"], 0)
        self.assertGreater(result.summary["kbbi"], 0)
        self.assertGreater(result.summary["gaya"], 0)

        for issue in result.issues:
            self.assertEqual(text[issue.start : issue.end], issue.original)

        kbbi_issue = next(i for i in result.issues if i.original == "Aktifitas")
        updated = apply_issue_to_text(
            text,
            kbbi_issue.start,
            kbbi_issue.end,
            kbbi_issue.suggestion or "",
        )
        self.assertTrue(updated.startswith("Aktivitas menulis"))

        payload = result.to_dict()
        self.assertIn("stats", payload)
        self.assertIn("summary", payload)
        self.assertIn("issues", payload)

    def test_deduplication_prefers_user_dictionary_on_same_span(self) -> None:
        text = "Saya berada dirumah sekarang."
        result = analyze_document(
            text,
            user_dictionary={"dirumah": "di kediaman"},
            whitelist=frozenset(),
        )
        matches = [i for i in result.issues if i.original == "dirumah"]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].rule_id, "user_custom_dict")
        self.assertEqual(matches[0].suggestion, "di kediaman")

    def test_engine_v2_3000_words_under_two_seconds(self) -> None:
        paragraph = (
            "Penulis non fiksi melakukan aktifitas riset dirumah agar supaya "
            "naskah dapat di tulis secara terstruktur dan mudah dipahami pembaca. "
        )
        long_text = "\n\n".join([paragraph * 10] * 16)
        self.assertGreaterEqual(len(long_text.split()), 3000)

        start = time.perf_counter()
        result = analyze_document(
            long_text,
            user_dictionary={},
            whitelist=frozenset(),
        )
        elapsed = time.perf_counter() - start

        self.assertLess(elapsed, 2.0)
        self.assertGreater(result.stats.word_count, 3000)
        self.assertGreater(result.summary["total"], 0)


if __name__ == "__main__":
    unittest.main()