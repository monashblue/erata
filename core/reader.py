from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024
SUPPORTED_EXTENSIONS = {".txt", ".md", ".docx"}

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_STOPWORDS_PATH = DATA_DIR / "stopwords_id.json"
DEFAULT_KBBI_PATH = DATA_DIR / "kbbi_tidak_baku.json"


class SuntingLokalError(Exception):
    """Base exception dengan pesan ramah pengguna."""


class FileReadError(SuntingLokalError):
    """Error saat validasi atau pembacaan file."""


class EmptyInputError(SuntingLokalError):
    """Error saat teks input atau isi file kosong."""


class InvalidConfigError(SuntingLokalError):
    """Error saat nilai ambang batas analisis tidak valid."""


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
        except ImportError as exc:
            raise FileReadError(
                "Library 'python-docx' belum terpasang. "
                "Jalankan 'pip install python-docx' di terminal."
            ) from exc

        try:
            doc = Document(io.BytesIO(data))
        except (zipfile.BadZipFile, KeyError, ValueError, Exception) as exc:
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