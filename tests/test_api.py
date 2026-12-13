from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from core.exporter import EXPORT_MIME_TYPES, export_to_docx
from core.reader import MAX_FILE_SIZE_BYTES, load_kbbi_nonstandard, read_file_bytes
from server import APP_VERSION, DictionaryStore, create_app


def _pick_single_kbbi_pair() -> tuple[str, str]:
    kbbi = load_kbbi_nonstandard()
    if "aktifitas" in kbbi:
        return "aktifitas", kbbi["aktifitas"]
    for key, val in kbbi.items():
        if key.isalpha():
            return key, val
    raise RuntimeError("Kamus KBBI tidak memiliki entri kata tunggal untuk pengujian.")


class TestApiEndpoints(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        tmp_path = Path(self._tmp_dir.name)
        self.whitelist_path = tmp_path / "user_whitelist.json"
        self.user_dict_path = tmp_path / "user_dictionary.json"

        store = DictionaryStore(
            user_whitelist_path=self.whitelist_path,
            user_dictionary_path=self.user_dict_path,
        )
        self.app = create_app(store=store)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.client.close()
        self._tmp_dir.cleanup()

    def test_root_and_health(self) -> None:
        root_res = self.client.get("/")
        self.assertEqual(root_res.status_code, 200)
        self.assertIn("SuntingLokal", root_res.text)

        health_res = self.client.get("/api/health")
        self.assertEqual(health_res.status_code, 200)
        body = health_res.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["version"], APP_VERSION)
        self.assertGreater(body["dictionaries"]["kbbi"], 0)
        self.assertEqual(body["dictionaries"]["user_whitelist"], 0)
        self.assertEqual(body["dictionaries"]["user_dictionary"], 0)

    def test_upload_txt_and_docx_valid(self) -> None:
        txt_res = self.client.post(
            "/api/upload",
            files={"file": ("catatan.txt", "Halo dunia sunting.".encode("utf-8"), "text/plain")},
        )
        self.assertEqual(txt_res.status_code, 200)
        txt_body = txt_res.json()
        self.assertEqual(txt_body["filename"], "catatan.txt")
        self.assertEqual(txt_body["text"], "Halo dunia sunting.")
        self.assertEqual(txt_body["word_count"], 3)

        docx_bytes = export_to_docx("Paragraf uji untuk unggah docx.")
        docx_res = self.client.post(
            "/api/upload",
            files={
                "file": (
                    "naskah.docx",
                    docx_bytes,
                    EXPORT_MIME_TYPES["docx"],
                )
            },
        )
        self.assertEqual(docx_res.status_code, 200)
        self.assertEqual(docx_res.json()["text"], "Paragraf uji untuk unggah docx.")

    def test_upload_rejects_unsupported_empty_and_oversized_files(self) -> None:
        pdf_res = self.client.post(
            "/api/upload",
            files={"file": ("dokumen.pdf", b"%PDF-1.4 dummy", "application/pdf")},
        )
        self.assertEqual(pdf_res.status_code, 400)
        self.assertEqual(pdf_res.json()["error"]["code"], "file_read_error")

        empty_res = self.client.post(
            "/api/upload",
            files={"file": ("kosong.txt", b"", "text/plain")},
        )
        self.assertEqual(empty_res.status_code, 400)
        self.assertEqual(empty_res.json()["error"]["code"], "empty_input")

        oversized_bytes = b"a" * (MAX_FILE_SIZE_BYTES + 1)
        big_res = self.client.post(
            "/api/upload",
            files={"file": ("besar.txt", oversized_bytes, "text/plain")},
        )
        self.assertEqual(big_res.status_code, 413)
        self.assertEqual(big_res.json()["error"]["code"], "payload_too_large")

    def test_analyze_success_and_error_cases(self) -> None:
        nonstandard, standard = _pick_single_kbbi_pair()
        res = self.client.post(
            "/api/analyze",
            json={"text": f"Penulisan kata {nonstandard}  perlu diperiksa."},
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("stats", data)
        self.assertIn("summary", data)
        self.assertIn("issues", data)
        rule_ids = {item["rule_id"] for item in data["issues"]}
        self.assertIn("kbbi_nonstandard", rule_ids)
        self.assertIn("mech_double_space", rule_ids)
        kbbi_issue = next(
            item for item in data["issues"] if item["rule_id"] == "kbbi_nonstandard"
        )
        self.assertEqual(kbbi_issue["suggestion"].lower(), standard.lower())

        empty_res = self.client.post("/api/analyze", json={"text": "   \n  "})
        self.assertEqual(empty_res.status_code, 400)
        self.assertEqual(empty_res.json()["error"]["code"], "empty_input")

        bad_cfg_res = self.client.post(
            "/api/analyze",
            json={"text": "Kalimat valid.", "config": {"max_sentence_words": 0}},
        )
        self.assertEqual(bad_cfg_res.status_code, 422)
        self.assertEqual(bad_cfg_res.json()["error"]["code"], "validation_error")

    def test_whitelist_add_and_delete_affects_analysis_immediately(self) -> None:
        nonstandard, _ = _pick_single_kbbi_pair()
        sample_text = f"Kata {nonstandard} dipakai sebagai contoh."

        before = self.client.post("/api/analyze", json={"text": sample_text}).json()
        self.assertTrue(
            any(item["rule_id"] == "kbbi_nonstandard" for item in before["issues"])
        )

        add_res = self.client.post(
            "/api/dictionary/whitelist",
            json={"word": nonstandard},
        )
        self.assertEqual(add_res.status_code, 200)
        self.assertIn(nonstandard, add_res.json()["whitelist"])

        after_add = self.client.post("/api/analyze", json={"text": sample_text}).json()
        self.assertFalse(
            any(item["rule_id"] == "kbbi_nonstandard" for item in after_add["issues"])
        )

        del_res = self.client.delete(
            "/api/dictionary/whitelist",
            params={"word": nonstandard},
        )
        self.assertEqual(del_res.status_code, 200)
        self.assertNotIn(nonstandard, del_res.json()["whitelist"])

        after_del = self.client.post("/api/analyze", json={"text": sample_text}).json()
        self.assertTrue(
            any(item["rule_id"] == "kbbi_nonstandard" for item in after_del["issues"])
        )

        missing_res = self.client.delete(
            "/api/dictionary/whitelist",
            params={"word": "tidak-ada-di-daftar"},
        )
        self.assertEqual(missing_res.status_code, 404)

    def test_custom_dictionary_crud_and_validation(self) -> None:
        upsert_res = self.client.post(
            "/api/dictionary/custom",
            json={"source": "ngoding santai", "suggestion": "memprogram santai"},
        )
        self.assertEqual(upsert_res.status_code, 200)
        self.assertEqual(
            upsert_res.json()["user_dictionary"]["ngoding santai"],
            "memprogram santai",
        )

        dict_res = self.client.get("/api/dictionary")
        self.assertEqual(dict_res.status_code, 200)
        self.assertIn("ngoding santai", dict_res.json()["user_dictionary"])

        analyze_res = self.client.post(
            "/api/analyze",
            json={"text": "Kami sedang ngoding santai di ruang kerja."},
        )
        self.assertEqual(analyze_res.status_code, 200)
        custom_issues = [
            item
            for item in analyze_res.json()["issues"]
            if item["rule_id"] == "user_custom_dict"
        ]
        self.assertEqual(len(custom_issues), 1)
        self.assertEqual(custom_issues[0]["suggestion"], "memprogram santai")

        identical_res = self.client.post(
            "/api/dictionary/custom",
            json={"source": "sama", "suggestion": "Sama"},
        )
        self.assertEqual(identical_res.status_code, 400)
        self.assertEqual(identical_res.json()["error"]["code"], "invalid_config")

        del_res = self.client.delete(
            "/api/dictionary/custom",
            params={"source": "ngoding santai"},
        )
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(del_res.json()["count"], 0)

        missing_res = self.client.delete(
            "/api/dictionary/custom",
            params={"source": "ngoding santai"},
        )
        self.assertEqual(missing_res.status_code, 404)

    def test_export_all_formats_and_validation(self) -> None:
        sample_text = "# Judul Naskah\n\nIni paragraf hasil suntingan."

        docx_res = self.client.post(
            "/api/export",
            json={
                "text": sample_text,
                "format": "docx",
                "filename": "../../draf_awal.docx",
            },
        )
        self.assertEqual(docx_res.status_code, 200)
        self.assertEqual(
            docx_res.headers["content-type"],
            EXPORT_MIME_TYPES["docx"],
        )
        self.assertIn(
            'filename="draf_awal-suntingan.docx"',
            docx_res.headers["content-disposition"],
        )
        self.assertEqual(
            read_file_bytes("unduhan.docx", docx_res.content),
            "Judul Naskah\n\nIni paragraf hasil suntingan.",
        )

        txt_res = self.client.post(
            "/api/export",
            json={"text": sample_text, "format": "txt", "filename": "esai.txt"},
        )
        self.assertEqual(txt_res.status_code, 200)
        self.assertEqual(txt_res.text, sample_text)

        md_res = self.client.post(
            "/api/export",
            json={"text": sample_text, "format": "md", "filename": "esai.md"},
        )
        self.assertEqual(md_res.status_code, 200)
        self.assertEqual(md_res.text, sample_text)

        report_res = self.client.post(
            "/api/export",
            json={
                "text": sample_text,
                "format": "report_md",
                "filename": "esai.docx",
            },
        )
        self.assertEqual(report_res.status_code, 200)
        self.assertIn(
            'filename="esai-laporan-audit.md"',
            report_res.headers["content-disposition"],
        )
        self.assertIn("# Laporan Audit Naskah (SuntingLokal v2.0)", report_res.text)

        bad_fmt = self.client.post(
            "/api/export",
            json={"text": sample_text, "format": "pdf"},
        )
        self.assertEqual(bad_fmt.status_code, 422)

        empty_export = self.client.post(
            "/api/export",
            json={"text": "   ", "format": "docx"},
        )
        self.assertEqual(empty_export.status_code, 400)


if __name__ == "__main__":
    unittest.main()