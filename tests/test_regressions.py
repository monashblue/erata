from __future__ import annotations

import unittest

from core.engine import analyze_document


class TestAuditRegressions(unittest.TestCase):
    def test_offsets_are_utf16_so_javascript_slices_match(self) -> None:
        text = "😀 Saya praktek hari ini."
        issues = analyze_document(text).to_dict()["issues"]
        item = next(i for i in issues if i["rule_id"] == "kbbi_nonstandard")
        utf16 = text.encode("utf-16-le")
        sliced = utf16[item["start"] * 2 : item["end"] * 2].decode("utf-16-le")
        self.assertEqual(sliced, item["original"])

    def test_offsets_unchanged_without_astral_characters(self) -> None:
        text = "Saya praktek hari ini."
        item = next(
            i
            for i in analyze_document(text).to_dict()["issues"]
            if i["rule_id"] == "kbbi_nonstandard"
        )
        self.assertEqual(text[item["start"] : item["end"]], "praktek")

    def test_sentence_capitalization_is_never_auto_safe(self) -> None:
        result = analyze_document("Tim merah vs. tim biru bertanding.")
        caps = [i for i in result.issues if i.rule_id == "mech_sentence_cap"]
        self.assertTrue(caps)
        self.assertTrue(all(not i.replacement_safe for i in caps))
        self.assertEqual(result.summary["auto_fixable"], 0)


if __name__ == "__main__":
    unittest.main()
