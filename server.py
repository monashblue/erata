from __future__ import annotations

import mimetypes
import threading
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from core.analyzer import (
    DEFAULT_MAX_PARAGRAPH_WORDS,
    DEFAULT_MAX_SENTENCE_WORDS,
    DEFAULT_MIN_WORD_REPETITION,
    MIN_REPETITION_WORD_LENGTH,
    AnalysisConfig,
    extract_words,
)
from core.engine import analyze_document
from core.exporter import (
    EXPORT_MIME_TYPES,
    build_content_disposition,
    export_audit_report_md,
    export_to_docx,
    export_to_text_bytes,
    sanitize_export_filename,
)
from core.reader import (
    DEFAULT_BOUND_FORMS_PATH,
    DEFAULT_DI_KE_PATH,
    DEFAULT_KBBI_PATH,
    DEFAULT_REDUNDANT_PHRASES_PATH,
    DEFAULT_STOPWORDS_PATH,
    DEFAULT_USER_DICTIONARY_PATH,
    DEFAULT_USER_WHITELIST_PATH,
    MAX_FILE_SIZE_BYTES,
    EmptyInputError,
    FileReadError,
    InvalidConfigError,
    load_bound_forms,
    load_di_ke_rules,
    load_kbbi_nonstandard,
    load_redundant_phrases,
    load_stopwords,
    load_user_dictionary,
    load_user_whitelist,
    read_file_bytes,
    save_user_dictionary,
    save_user_whitelist,
    validate_file_extension,
)

# Muat peta MIME bawaan OS lalu timpa .js/.css agar ES module tidak diblokir di Windows.
mimetypes.init()
mimetypes.add_type("text/javascript", ".js", strict=True)
mimetypes.add_type("text/javascript", ".mjs", strict=True)
mimetypes.add_type("text/css", ".css", strict=True)

APP_VERSION = "2.0.0"
PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_WEB_DIR = PROJECT_ROOT / "web"
UPLOAD_CHUNK_SIZE = 64 * 1024


class AnalysisConfigPayload(BaseModel):
    max_sentence_words: int = Field(default=DEFAULT_MAX_SENTENCE_WORDS, ge=1, le=500)
    max_paragraph_words: int = Field(default=DEFAULT_MAX_PARAGRAPH_WORDS, ge=1, le=2000)
    min_word_repetition: int = Field(default=DEFAULT_MIN_WORD_REPETITION, ge=2, le=50)
    min_repetition_word_length: int = Field(
        default=MIN_REPETITION_WORD_LENGTH, ge=1, le=30
    )

    def to_domain(self) -> AnalysisConfig:
        return AnalysisConfig(
            max_sentence_words=self.max_sentence_words,
            max_paragraph_words=self.max_paragraph_words,
            min_word_repetition=self.min_word_repetition,
            min_repetition_word_length=self.min_repetition_word_length,
        )


class AnalyzeRequest(BaseModel):
    text: str
    config: AnalysisConfigPayload | None = None


class WhitelistAddRequest(BaseModel):
    word: str


class CustomDictUpsertRequest(BaseModel):
    source: str
    suggestion: str


class ExportRequest(BaseModel):
    text: str
    format: Literal["docx", "txt", "md", "report_md"]
    filename: str | None = None
    config: AnalysisConfigPayload | None = None


def _file_signature(path: Path) -> tuple[bool, int | None, int | None]:
    try:
        stat = path.stat()
        return (True, stat.st_mtime_ns, stat.st_size)
    except FileNotFoundError:
        return (False, None, None)


def _normalize_user_term(value: str) -> str:
    return value.replace("’", "'").strip().lower()


def _validate_text_byte_limit(text: str) -> None:
    if len(text.encode("utf-8")) > MAX_FILE_SIZE_BYTES:
        max_mb = MAX_FILE_SIZE_BYTES // (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"Ukuran teks melebihi batas maksimal {max_mb} MB.",
        )


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


class DictionaryStore:
    """Cache kamus lokal berbasis mtime file yang aman untuk akses paralel."""

    def __init__(
        self,
        *,
        stopwords_path: Path = DEFAULT_STOPWORDS_PATH,
        kbbi_path: Path = DEFAULT_KBBI_PATH,
        bound_forms_path: Path = DEFAULT_BOUND_FORMS_PATH,
        di_ke_path: Path = DEFAULT_DI_KE_PATH,
        redundant_phrases_path: Path = DEFAULT_REDUNDANT_PHRASES_PATH,
        user_whitelist_path: Path = DEFAULT_USER_WHITELIST_PATH,
        user_dictionary_path: Path = DEFAULT_USER_DICTIONARY_PATH,
    ) -> None:
        self.paths: dict[str, Path] = {
            "stopwords": Path(stopwords_path),
            "kbbi": Path(kbbi_path),
            "bound_forms": Path(bound_forms_path),
            "di_ke": Path(di_ke_path),
            "redundant_phrases": Path(redundant_phrases_path),
            "user_whitelist": Path(user_whitelist_path),
            "user_dictionary": Path(user_dictionary_path),
        }
        self._loaders: dict[str, Any] = {
            "stopwords": load_stopwords,
            "kbbi": load_kbbi_nonstandard,
            "bound_forms": load_bound_forms,
            "di_ke": load_di_ke_rules,
            "redundant_phrases": load_redundant_phrases,
            "user_whitelist": load_user_whitelist,
            "user_dictionary": load_user_dictionary,
        }
        self._cache: dict[str, tuple[tuple[bool, int | None, int | None], Any]] = {}
        self._lock = threading.Lock()

    def _get(self, key: str) -> Any:
        path = self.paths[key]
        with self._lock:
            sig = _file_signature(path)
            cached = self._cache.get(key)
            if cached is not None and cached[0] == sig:
                return cached[1]
            value = self._loaders[key](path)
            self._cache[key] = (sig, value)
            return value

    def get_analysis_bundle(self) -> dict[str, Any]:
        return {
            "stopwords": self._get("stopwords"),
            "kbbi_map": self._get("kbbi"),
            "bound_forms": self._get("bound_forms"),
            "di_ke_rules": self._get("di_ke"),
            "redundant_phrases": self._get("redundant_phrases"),
            "user_dictionary": self._get("user_dictionary"),
            "whitelist": self._get("user_whitelist"),
        }

    def get_counts(self) -> dict[str, int]:
        bundle = self.get_analysis_bundle()
        bound_forms = bundle["bound_forms"]
        di_ke_rules = bundle["di_ke_rules"]
        return {
            "kbbi": len(bundle["kbbi_map"]),
            "bound_forms_explicit": len(bound_forms["explicit_pairs"]),
            "bound_forms_prefixes": len(bound_forms["safe_prefixes"]),
            "redundant_phrases": len(bundle["redundant_phrases"]),
            "di_ke_prepositions": len(di_ke_rules["attached_prepositions"]),
            "di_ke_passive_verbs": len(di_ke_rules["separated_passive_verbs"]),
            "stopwords": len(bundle["stopwords"]),
            "user_whitelist": len(bundle["whitelist"]),
            "user_dictionary": len(bundle["user_dictionary"]),
        }

    def list_whitelist(self) -> list[str]:
        return sorted(self._get("user_whitelist"))

    def add_whitelist_word(self, word: str) -> tuple[str, list[str]]:
        normalized = _normalize_user_term(word)
        if not normalized:
            raise InvalidConfigError("Kata atau frasa whitelist tidak boleh kosong.")

        path = self.paths["user_whitelist"]
        with self._lock:
            current = set(load_user_whitelist(path))
            current.add(normalized)
            updated = save_user_whitelist(current, path)
            self._cache["user_whitelist"] = (_file_signature(path), frozenset(updated))
            return normalized, updated

    def remove_whitelist_word(self, word: str) -> tuple[str, list[str]]:
        normalized = _normalize_user_term(word)
        if not normalized:
            raise InvalidConfigError("Kata atau frasa whitelist tidak boleh kosong.")

        path = self.paths["user_whitelist"]
        with self._lock:
            current = set(load_user_whitelist(path))
            if normalized not in current:
                raise HTTPException(
                    status_code=404,
                    detail=f"Kata '{normalized}' tidak ditemukan di whitelist.",
                )
            current.remove(normalized)
            updated = save_user_whitelist(current, path)
            self._cache["user_whitelist"] = (_file_signature(path), frozenset(updated))
            return normalized, updated

    def list_user_dictionary(self) -> dict[str, str]:
        return dict(sorted(self._get("user_dictionary").items()))

    def upsert_user_dictionary_entry(
        self,
        source: str,
        suggestion: str,
    ) -> tuple[str, str, dict[str, str]]:
        norm_source = _normalize_user_term(source)
        norm_suggestion = suggestion.strip()
        if not norm_source or not norm_suggestion:
            raise InvalidConfigError(
                "Kata sumber dan saran perbaikan pada kamus pribadi tidak boleh kosong."
            )
        if norm_source == norm_suggestion.lower():
            raise InvalidConfigError(
                f"Kata sumber '{norm_source}' tidak boleh sama dengan saran perbaikannya."
            )

        path = self.paths["user_dictionary"]
        with self._lock:
            current = dict(load_user_dictionary(path))
            current[norm_source] = norm_suggestion
            updated = save_user_dictionary(current, path)
            self._cache["user_dictionary"] = (_file_signature(path), dict(updated))
            return norm_source, norm_suggestion, updated

    def remove_user_dictionary_entry(self, source: str) -> tuple[str, dict[str, str]]:
        norm_source = _normalize_user_term(source)
        if not norm_source:
            raise InvalidConfigError("Kata sumber kamus pribadi tidak boleh kosong.")

        path = self.paths["user_dictionary"]
        with self._lock:
            current = dict(load_user_dictionary(path))
            if norm_source not in current:
                raise HTTPException(
                    status_code=404,
                    detail=f"Entri '{norm_source}' tidak ditemukan di kamus pribadi.",
                )
            del current[norm_source]
            updated = save_user_dictionary(current, path)
            self._cache["user_dictionary"] = (_file_signature(path), dict(updated))
            return norm_source, updated


def create_app(
    *,
    store: DictionaryStore | None = None,
    web_dir: Path | None = None,
) -> FastAPI:
    app = FastAPI(
        title="SuntingLokal API",
        version=APP_VERSION,
        description="Server lokal offline untuk swasunting naskah bahasa Indonesia.",
    )
    dict_store = store or DictionaryStore()
    active_web_dir = Path(web_dir) if web_dir is not None else DEFAULT_WEB_DIR

    @app.exception_handler(EmptyInputError)
    async def handle_empty_input(_: Request, exc: EmptyInputError) -> JSONResponse:
        return _error_response(400, "empty_input", str(exc))

    @app.exception_handler(InvalidConfigError)
    async def handle_invalid_config(
        _: Request, exc: InvalidConfigError
    ) -> JSONResponse:
        return _error_response(400, "invalid_config", str(exc))

    @app.exception_handler(FileReadError)
    async def handle_file_read(_: Request, exc: FileReadError) -> JSONResponse:
        return _error_response(400, "file_read_error", str(exc))

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_: Request, exc: HTTPException) -> JSONResponse:
        code_map = {
            400: "bad_request",
            404: "not_found",
            413: "payload_too_large",
            422: "validation_error",
        }
        code = code_map.get(exc.status_code, f"http_{exc.status_code}")
        message = exc.detail if isinstance(exc.detail, str) else "Permintaan gagal diproses."
        return _error_response(exc.status_code, code, message)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        fields = [
            ".".join(str(part) for part in err.get("loc", ()) if part != "body")
            for err in exc.errors()
        ]
        field_summary = ", ".join(filter(None, fields)) or "payload"
        message = (
            f"Data permintaan tidak valid pada bagian: {field_summary}. "
            "Periksa kembali tipe data dan batas nilainya."
        )
        return _error_response(422, "validation_error", message)

    @app.get("/api/health")
    def health_check() -> dict[str, Any]:
        return {
            "status": "ok",
            "app": "SuntingLokal",
            "version": APP_VERSION,
            "dictionaries": dict_store.get_counts(),
        }

    @app.post("/api/upload")
    async def upload_file(file: UploadFile = File(...)) -> dict[str, Any]:
        raw_filename = (file.filename or "").strip()
        if not raw_filename:
            raise FileReadError("Nama file unggahan tidak ditemukan.")

        safe_display_name = Path(raw_filename.replace("\\", "/")).name
        validate_file_extension(safe_display_name)

        chunks: list[bytes] = []
        total_bytes = 0
        try:
            while True:
                chunk = await file.read(UPLOAD_CHUNK_SIZE)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_FILE_SIZE_BYTES:
                    max_mb = MAX_FILE_SIZE_BYTES // (1024 * 1024)
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            f"Ukuran file melebihi batas maksimal {max_mb} MB. "
                            "Perkecil ukuran file atau tempel teksnya secara langsung."
                        ),
                    )
                chunks.append(chunk)
        finally:
            await file.close()

        text = read_file_bytes(safe_display_name, b"".join(chunks))
        return {
            "filename": safe_display_name,
            "text": text,
            "char_count": len(text),
            "word_count": len(extract_words(text)),
        }

    @app.post("/api/analyze")
    def analyze_endpoint(payload: AnalyzeRequest) -> dict[str, Any]:
        _validate_text_byte_limit(payload.text)
        config = payload.config.to_domain() if payload.config is not None else None
        bundle = dict_store.get_analysis_bundle()
        result = analyze_document(
            text=payload.text,
            config=config,
            stopwords=bundle["stopwords"],
            kbbi_map=bundle["kbbi_map"],
            bound_forms=bundle["bound_forms"],
            di_ke_rules=bundle["di_ke_rules"],
            redundant_phrases=bundle["redundant_phrases"],
            user_dictionary=bundle["user_dictionary"],
            whitelist=bundle["whitelist"],
        )
        return result.to_dict()

    @app.get("/api/dictionary")
    def get_dictionary_state() -> dict[str, Any]:
        counts = dict_store.get_counts()
        builtin_counts = {
            k: v
            for k, v in counts.items()
            if k not in {"user_whitelist", "user_dictionary"}
        }
        return {
            "whitelist": dict_store.list_whitelist(),
            "user_dictionary": dict_store.list_user_dictionary(),
            "builtin_counts": builtin_counts,
        }

    @app.post("/api/dictionary/whitelist")
    def add_whitelist(payload: WhitelistAddRequest) -> dict[str, Any]:
        added, updated = dict_store.add_whitelist_word(payload.word)
        return {
            "added": added,
            "whitelist": updated,
            "count": len(updated),
        }

    @app.delete("/api/dictionary/whitelist")
    def delete_whitelist(word: str = Query(..., min_length=1)) -> dict[str, Any]:
        removed, updated = dict_store.remove_whitelist_word(word)
        return {
            "removed": removed,
            "whitelist": updated,
            "count": len(updated),
        }

    @app.post("/api/dictionary/custom")
    def upsert_custom_dictionary(payload: CustomDictUpsertRequest) -> dict[str, Any]:
        source, suggestion, updated = dict_store.upsert_user_dictionary_entry(
            payload.source,
            payload.suggestion,
        )
        return {
            "entry": {"source": source, "suggestion": suggestion},
            "user_dictionary": updated,
            "count": len(updated),
        }

    @app.delete("/api/dictionary/custom")
    def delete_custom_dictionary(
        source: str = Query(..., min_length=1),
    ) -> dict[str, Any]:
        removed, updated = dict_store.remove_user_dictionary_entry(source)
        return {
            "removed": removed,
            "user_dictionary": updated,
            "count": len(updated),
        }

    @app.post("/api/export")
    def export_endpoint(payload: ExportRequest) -> Response:
        _validate_text_byte_limit(payload.text)

        if payload.format == "docx":
            content = export_to_docx(payload.text, title=payload.filename)
            download_name = sanitize_export_filename(
                payload.filename, extension=".docx", suffix="-suntingan"
            )
        elif payload.format == "txt":
            content = export_to_text_bytes(payload.text)
            download_name = sanitize_export_filename(
                payload.filename, extension=".txt", suffix="-suntingan"
            )
        elif payload.format == "md":
            content = export_to_text_bytes(payload.text)
            download_name = sanitize_export_filename(
                payload.filename, extension=".md", suffix="-suntingan"
            )
        else:
            config = payload.config.to_domain() if payload.config is not None else None
            bundle = dict_store.get_analysis_bundle()
            result = analyze_document(
                text=payload.text,
                config=config,
                stopwords=bundle["stopwords"],
                kbbi_map=bundle["kbbi_map"],
                bound_forms=bundle["bound_forms"],
                di_ke_rules=bundle["di_ke_rules"],
                redundant_phrases=bundle["redundant_phrases"],
                user_dictionary=bundle["user_dictionary"],
                whitelist=bundle["whitelist"],
            )
            content = export_audit_report_md(
                result=result,
                source_filename=payload.filename,
            )
            download_name = sanitize_export_filename(
                payload.filename, extension=".md", suffix="-laporan-audit"
            )

        return Response(
            content=content,
            media_type=EXPORT_MIME_TYPES[payload.format],
            headers={
                "Content-Disposition": build_content_disposition(download_name),
                "X-Content-Type-Options": "nosniff",
            },
        )

    if active_web_dir.exists() and active_web_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(active_web_dir)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_index() -> Response:
        index_path = active_web_dir / "index.html"
        if not index_path.exists():
            return _error_response(
                404,
                "frontend_missing",
                "File web/index.html belum tersedia.",
            )
        return FileResponse(index_path)

    return app


app = create_app()