from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Collection, Mapping

MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024
SUPPORTED_EXTENSIONS = {".txt", ".md", ".docx"}

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_STOPWORDS_PATH = DATA_DIR / "stopwords_id.json"
DEFAULT_KBBI_PATH = DATA_DIR / "kbbi_tidak_baku.json"
DEFAULT_BOUND_FORMS_PATH = DATA_DIR / "bentuk_terikat.json"
DEFAULT_REDUNDANT_PHRASES_PATH = DATA_DIR / "frasa_mubazir.json"
DEFAULT_DI_KE_PATH = DATA_DIR / "pola_di_ke.json"
DEFAULT_USER_WHITELIST_PATH = DATA_DIR / "user_whitelist.json"
DEFAULT_USER_DICTIONARY_PATH = DATA_DIR / "user_dictionary.json"


class SuntingLokalError(Exception):
    """Base exception dengan pesan ramah pengguna."""


class FileReadError(SuntingLokalError):
    """Error saat validasi atau pembacaan file."""


class EmptyInputError(SuntingLokalError):
    """Error saat teks input atau isi file kosong."""


class InvalidConfigError(SuntingLokalError):
    """Error saat nilai ambang batas analisis atau data kamus tidak valid."""


def normalize_text(text: str) -> str:
    cleaned = text.lstrip("\ufeff").replace("\x00", "")
    return cleaned.replace("\r\n", "\n").replace("\r", "\n")


def validate_file_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        supported_list = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise FileReadError(
            f"Format file '{ext or '(tanpa ekstensi)'}' tidak didukung. "
            f"Gunakan file dengan format: {supported_list}."
        )
    return ext


def validate_file_size(size_bytes: int) -> None:
    if size_bytes == 0:
        raise EmptyInputError("File kosong (0 byte). Pilih file yang berisi naskah.")
    if size_bytes > MAX_FILE_SIZE_BYTES:
        max_mb = MAX_FILE_SIZE_BYTES // (1024 * 1024)
        raise FileReadError(
            f"Ukuran file melebihi batas maksimal {max_mb} MB. "
            "Perkecil ukuran file atau tempel teksnya secara langsung."
        )


def read_file_bytes(filename: str, data: bytes) -> str:
    ext = validate_file_extension(filename)
    validate_file_size(len(data))

    if ext in {".txt", ".md"}:
        try:
            raw_text = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise FileReadError(
                "File teks tidak dapat dibaca dengan encoding UTF-8. "
                "Simpan ulang file tersebut menggunakan encoding UTF-8 lalu coba lagi."
            ) from exc
    elif ext == ".docx":
        try:
            from docx import Document
            from docx.opc.exceptions import PackageNotFoundError
        except ImportError as exc:
            raise FileReadError(
                "Library 'python-docx' belum terpasang. "
                "Jalankan 'pip install python-docx' di terminal."
            ) from exc

        docx_errors: tuple[type[BaseException], ...] = (
            zipfile.BadZipFile,
            KeyError,
            ValueError,
            OSError,
            PackageNotFoundError,
        )
        try:
            from lxml.etree import XMLSyntaxError

            docx_errors = (*docx_errors, XMLSyntaxError)
        except ImportError:
            pass

        try:
            doc = Document(io.BytesIO(data))
        except docx_errors as exc:
            raise FileReadError(
                "File .docx tidak dapat dibaca. Pastikan file tidak rusak, "
                "tidak terenkripsi password, dan benar-benar berformat Word (.docx)."
            ) from exc

        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        raw_text = "\n\n".join(paragraphs)
    else:
        raise FileReadError(f"Format file '{ext}' tidak didukung.")

    normalized = normalize_text(raw_text)
    if not normalized.strip():
        raise EmptyInputError(
            "File tidak berisi teks yang dapat dianalisis (kosong atau hanya spasi)."
        )
    return normalized


def read_file_path(file_path: str | Path) -> str:
    path = Path(file_path)
    if not path.exists():
        raise FileReadError(f"File tidak ditemukan: {path}")
    if not path.is_file():
        raise FileReadError(f"Path bukan merupakan file: {path}")

    validate_file_extension(path.name)
    validate_file_size(path.stat().st_size)
    return read_file_bytes(path.name, path.read_bytes())


def load_stopwords(json_path: str | Path | None = None) -> frozenset[str]:
    path = Path(json_path) if json_path is not None else DEFAULT_STOPWORDS_PATH
    if not path.exists():
        raise FileReadError(f"File stopwords tidak ditemukan: {path}")

    try:
        raw_data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FileReadError(
            f"File stopwords tidak dapat dibaca sebagai JSON valid: {path}"
        ) from exc

    if not isinstance(raw_data, list) or not all(isinstance(w, str) for w in raw_data):
        raise FileReadError(
            "Format stopwords_id.json harus berupa array JSON berisi daftar string."
        )

    return frozenset(word.strip().lower() for word in raw_data if word.strip())


def load_kbbi_nonstandard(json_path: str | Path | None = None) -> dict[str, str]:
    path = Path(json_path) if json_path is not None else DEFAULT_KBBI_PATH
    if not path.exists():
        raise FileReadError(f"File kamus KBBI tidak ditemukan: {path}")

    try:
        raw_data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FileReadError(
            f"File kamus KBBI tidak dapat dibaca sebagai JSON valid: {path}"
        ) from exc

    if not isinstance(raw_data, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in raw_data.items()
    ):
        raise FileReadError(
            "Format kbbi_tidak_baku.json harus berupa objek JSON pasangan string."
        )

    cleaned: dict[str, str] = {}
    for key, val in raw_data.items():
        norm_key = key.strip().lower()
        norm_val = val.strip()
        if norm_key and norm_val:
            cleaned[norm_key] = norm_val
    return cleaned


def load_user_whitelist(json_path: str | Path | None = None) -> frozenset[str]:
    path = Path(json_path) if json_path is not None else DEFAULT_USER_WHITELIST_PATH
    if not path.exists():
        return frozenset()

    try:
        raw_data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FileReadError(
            f"File whitelist pengguna tidak dapat dibaca sebagai JSON valid: {path}"
        ) from exc

    if not isinstance(raw_data, list) or not all(isinstance(w, str) for w in raw_data):
        raise FileReadError(
            "Format user_whitelist.json harus berupa array JSON berisi daftar string."
        )

    return frozenset(
        word.replace("’", "'").strip().lower() for word in raw_data if word.strip()
    )


def save_user_whitelist(
    words: Collection[str],
    json_path: str | Path | None = None,
) -> list[str]:
    path = Path(json_path) if json_path is not None else DEFAULT_USER_WHITELIST_PATH
    cleaned = sorted(
        {word.replace("’", "'").strip().lower() for word in words if word.strip()}
    )
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(cleaned, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        raise FileReadError(
            f"Gagal menyimpan file whitelist pengguna: {path}"
        ) from exc
    return cleaned


def load_user_dictionary(json_path: str | Path | None = None) -> dict[str, str]:
    path = Path(json_path) if json_path is not None else DEFAULT_USER_DICTIONARY_PATH
    if not path.exists():
        return {}

    try:
        raw_data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FileReadError(
            f"File kamus pribadi tidak dapat dibaca sebagai JSON valid: {path}"
        ) from exc

    if not isinstance(raw_data, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in raw_data.items()
    ):
        raise FileReadError(
            "Format user_dictionary.json harus berupa objek JSON pasangan string."
        )

    cleaned: dict[str, str] = {}
    for key, val in raw_data.items():
        norm_key = key.replace("’", "'").strip().lower()
        norm_val = val.strip()
        if norm_key and norm_val and norm_key != norm_val.lower():
            cleaned[norm_key] = norm_val
    return cleaned


def save_user_dictionary(
    entries: Mapping[str, str],
    json_path: str | Path | None = None,
) -> dict[str, str]:
    path = Path(json_path) if json_path is not None else DEFAULT_USER_DICTIONARY_PATH
    cleaned: dict[str, str] = {}
    for raw_key, raw_val in entries.items():
        norm_key = raw_key.replace("’", "'").strip().lower()
        norm_val = raw_val.strip()
        if not norm_key or not norm_val:
            raise InvalidConfigError(
                "Kata sumber dan saran perbaikan pada kamus pribadi tidak boleh kosong."
            )
        if norm_key == norm_val.lower():
            raise InvalidConfigError(
                f"Kata sumber '{norm_key}' tidak boleh sama dengan saran perbaikannya."
            )
        cleaned[norm_key] = norm_val

    ordered = dict(sorted(cleaned.items()))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        raise FileReadError(
            f"Gagal menyimpan file kamus pribadi: {path}"
        ) from exc
    return ordered

def load_bound_forms(json_path: str | Path | None = None) -> dict[str, object]:
    path = Path(json_path) if json_path is not None else DEFAULT_BOUND_FORMS_PATH
    if not path.exists():
        raise FileReadError(f"File bentuk terikat tidak ditemukan: {path}")

    try:
        raw_data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FileReadError(
            f"File bentuk terikat tidak dapat dibaca sebagai JSON valid: {path}"
        ) from exc

    if not isinstance(raw_data, dict):
        raise FileReadError("Format bentuk_terikat.json harus berupa objek JSON.")

    explicit_raw = raw_data.get("explicit_pairs", {})
    prefixes_raw = raw_data.get("safe_prefixes", [])
    blocked_raw = raw_data.get("blocked_followers", [])

    if (
        not isinstance(explicit_raw, dict)
        or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in explicit_raw.items()
        )
        or not isinstance(prefixes_raw, list)
        or not all(isinstance(item, str) for item in prefixes_raw)
        or not isinstance(blocked_raw, list)
        or not all(isinstance(item, str) for item in blocked_raw)
    ):
        raise FileReadError(
            "Struktur bentuk_terikat.json tidak valid "
            "(butuh explicit_pairs, safe_prefixes, dan blocked_followers)."
        )

    explicit_pairs = {
        k.strip().lower(): v.strip()
        for k, v in explicit_raw.items()
        if k.strip() and v.strip()
    }
    safe_prefixes = tuple(
        sorted({item.strip().lower() for item in prefixes_raw if item.strip()})
    )
    blocked_followers = frozenset(
        item.strip().lower() for item in blocked_raw if item.strip()
    )
    return {
        "explicit_pairs": explicit_pairs,
        "safe_prefixes": safe_prefixes,
        "blocked_followers": blocked_followers,
    }


def load_redundant_phrases(
    json_path: str | Path | None = None,
) -> dict[str, dict[str, str | None]]:
    path = Path(json_path) if json_path is not None else DEFAULT_REDUNDANT_PHRASES_PATH
    if not path.exists():
        raise FileReadError(f"File frasa mubazir tidak ditemukan: {path}")

    try:
        raw_data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FileReadError(
            f"File frasa mubazir tidak dapat dibaca sebagai JSON valid: {path}"
        ) from exc

    if not isinstance(raw_data, dict):
        raise FileReadError("Format frasa_mubazir.json harus berupa objek JSON.")

    cleaned: dict[str, dict[str, str | None]] = {}
    for raw_key, raw_entry in raw_data.items():
        if not isinstance(raw_key, str) or not isinstance(raw_entry, dict):
            raise FileReadError(
                "Setiap entri frasa_mubazir.json harus berupa pasangan frasa dan objek."
            )
        suggestion = raw_entry.get("suggestion")
        reason = raw_entry.get("reason")
        if (suggestion is not None and not isinstance(suggestion, str)) or not isinstance(
            reason, str
        ):
            raise FileReadError(
                f"Entri frasa_mubazir.json tidak valid untuk kunci '{raw_key}'."
            )
        norm_key = raw_key.strip().lower()
        if norm_key and reason.strip():
            cleaned[norm_key] = {
                "suggestion": suggestion.strip() if isinstance(suggestion, str) and suggestion.strip() else None,
                "reason": reason.strip(),
            }
    return cleaned


def load_di_ke_rules(json_path: str | Path | None = None) -> dict[str, object]:
    path = Path(json_path) if json_path is not None else DEFAULT_DI_KE_PATH
    if not path.exists():
        raise FileReadError(f"File pola di/ke tidak ditemukan: {path}")

    try:
        raw_data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FileReadError(
            f"File pola di/ke tidak dapat dibaca sebagai JSON valid: {path}"
        ) from exc

    if not isinstance(raw_data, dict):
        raise FileReadError("Format pola_di_ke.json harus berupa objek JSON.")

    attached_raw = raw_data.get("attached_prepositions", {})
    verbs_raw = raw_data.get("separated_passive_verbs", [])
    exceptions_raw = raw_data.get("kan_noun_exceptions", [])

    if (
        not isinstance(attached_raw, dict)
        or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in attached_raw.items()
        )
        or not isinstance(verbs_raw, list)
        or not all(isinstance(item, str) for item in verbs_raw)
        or not isinstance(exceptions_raw, list)
        or not all(isinstance(item, str) for item in exceptions_raw)
    ):
        raise FileReadError(
            "Struktur pola_di_ke.json tidak valid "
            "(butuh attached_prepositions, separated_passive_verbs, dan kan_noun_exceptions)."
        )

    attached_prepositions = {
        k.strip().lower(): v.strip()
        for k, v in attached_raw.items()
        if k.strip() and v.strip()
    }
    separated_passive_verbs = frozenset(
        item.strip().lower() for item in verbs_raw if item.strip()
    )
    kan_noun_exceptions = frozenset(
        item.strip().lower() for item in exceptions_raw if item.strip()
    )
    return {
        "attached_prepositions": attached_prepositions,
        "separated_passive_verbs": separated_passive_verbs,
        "kan_noun_exceptions": kan_noun_exceptions,
    }