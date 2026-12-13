from __future__ import annotations

import time
import unittest

from core.analyzer import AnalysisConfig
from core.engine import analyze_document
from core.reader import (
    DEFAULT_BOUND_FORMS_PATH,
    DEFAULT_DI_KE_PATH,
    DEFAULT_KBBI_PATH,
    DEFAULT_REDUNDANT_PHRASES_PATH,
    DEFAULT_STOPWORDS_PATH,
    load_bound_forms,
    load_di_ke_rules,
    load_kbbi_nonstandard,
    load_redundant_phrases,
    load_stopwords,
)


class TestDictionaryDataIntegrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.kbbi = load_kbbi_nonstandard(DEFAULT_KBBI_PATH)
        cls.bound = load_bound_forms(DEFAULT_BOUND_FORMS_PATH)
        cls.di_ke = load_di_ke_rules(DEFAULT_DI_KE_PATH)
        cls.redundant = load_redundant_phrases(DEFAULT_REDUNDANT_PHRASES_PATH)
        cls.stopwords = load_stopwords(DEFAULT_STOPWORDS_PATH)

    def test_kbbi_entries_are_well_formed_and_non_circular(self) -> None:
        self.assertGreaterEqual(len(self.kbbi), 1000)

        standard_targets = {val.strip().lower() for val in self.kbbi.values()}
        for bad_word, good_word in self.kbbi.items():
            norm_bad = bad_word.strip().lower()
            norm_good = good_word.strip()
            self.assertTrue(norm_bad, "Kunci KBBI tidak boleh kosong.")
            self.assertTrue(norm_good, f"Saran KBBI kosong untuk '{bad_word}'.")
            self.assertNotEqual(
                norm_bad,
                norm_good.lower(),
                f"Pasangan KBBI identik pada '{bad_word}' -> '{good_word}'.",
            )
            self.assertNotIn(
                norm_bad,
                standard_targets,
                f"Kata tidak baku '{norm_bad}' juga muncul sebagai saran baku di KBBI.",
            )

    def test_kbbi_has_no_direct_collision_with_bound_or_di_ke_rules(self) -> None:
        explicit_pairs = {
            k.strip().lower() for k in self.bound["explicit_pairs"].keys()
        }
        attached_preps = {
            k.strip().lower() for k in self.di_ke["attached_prepositions"].keys()
        }
        passive_verbs = {
            v.strip().lower() for v in self.di_ke["separated_passive_verbs"]
        }

        for bad_word in self.kbbi:
            norm_bad = bad_word.strip().lower()
            self.assertNotIn(
                norm_bad,
                explicit_pairs,
                f"Konflik KBBI vs bentuk_terikat.json pada '{norm_bad}'.",
            )
            self.assertNotIn(
                norm_bad,
                attached_preps,
                f"Konflik KBBI vs pola_di_ke.json (preposisi) pada '{norm_bad}'.",
            )
            self.assertNotIn(
                norm_bad,
                passive_verbs,
                f"Konflik KBBI vs pola_di_ke.json (verba pasif) pada '{norm_bad}'.",
            )

    def test_redundant_phrases_have_valid_entries(self) -> None:
        self.assertGreater(len(self.redundant), 0)
        for phrase, entry in self.redundant.items():
            self.assertTrue(phrase.strip(), "Frasa mubazir tidak boleh kosong.")
            self.assertTrue(
                entry.get("reason") and entry["reason"].strip(),
                f"Alasan kosong untuk frasa mubazir '{phrase}'.",
            )

    def test_engine_performance_with_current_dictionaries_under_two_seconds(self) -> None:
        base_paragraph = (
            "Peneliti menyusun laporan kebijakan publik secara terukur berdasarkan "
            "temuan lapangan, wawancara narasumber, serta evaluasi program daerah "
            "agar rekomendasi dapat diterapkan secara bertahap dan transparan. "
        )
        # Sekitar 3.100 kata untuk menguji beban pipeline penuh.
        long_text = (base_paragraph * 155).strip()

        started = time.perf_counter()
        result = analyze_document(
            text=long_text,
            config=AnalysisConfig(),
            stopwords=self.stopwords,
            kbbi_map=self.kbbi,
            bound_forms=self.bound,
            di_ke_rules=self.di_ke,
            redundant_phrases=self.redundant,
            user_dictionary={},
            whitelist=frozenset(),
        )
        elapsed = time.perf_counter() - started

        self.assertGreaterEqual(result.stats.word_count, 3000)
        self.assertLess(
            elapsed,
            2.0,
            f"Waktu analisis {result.stats.word_count} kata terlalu lambat: {elapsed:.3f}s",
        )


if __name__ == "__main__":
    unittest.main()