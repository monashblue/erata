from __future__ import annotations

import io
import re
from urllib.parse import quote

from core.engine import DocumentAnalysisResult
from core.models import (
    CATEGORY_EYD,
    CATEGORY_KBBI,
    CATEGORY_MECHANICAL,
    CATEGORY_STYLE,
    CONFIDENCE_HIGH,
)
from core.reader import EmptyInputError, FileReadError, normalize_text

SUPPORTED_EXPORT_FORMATS = frozenset({"docx", "txt", "md", "report_md"})

EXPORT_MIME_TYPES: dict[str, str] = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
    "report_md": "text/markdown; charset=utf-8",
}

CATEGORY_LABELS: dict[str, str] = {
    CATEGORY_MECHANICAL: "Ejaan Mekanis",
    CATEGORY_EYD: "EYD",
    CATEGORY_KBBI: "KBBI & Kamus Pribadi",
    CATEGORY_STYLE: "Gaya Bahasa",
}

WINDOWS_RESERVED_NAMES = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{i}" for i in range(1, 10)),
        *(f"lpt{i}" for i in range(1, 10)),
    }
)

ILLEGAL_FILENAME_CHARS_PATTERN = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
TRAILING_EXTENSION_PATTERN = re.compile(r"\.[A-Za-z0-9]{1,10}$")
MARKDOWN_HEADING_PATTERN = re.compile(r"^(#{1,3})\s+(.+?)\s*#*$")


def sanitize_export_filename(
    filename: str | None,
    extension: str,
    suffix: str = "-suntingan",
    default_stem: str = "naskah",
    max_stem_length: int = 80,
) -> str:
    """Membersihkan nama file ekspor agar aman lintas OS dan bebas path traversal."""
    normalized_ext = extension.strip().lower()
    if not normalized_ext.startswith("."):
        normalized_ext = f".{normalized_ext}"

    raw_name = (filename or "").strip()
    # Pecah dengan kedua pemisah agar path traversal Windows/macOS tertangani konsisten.
    segments = [part for part in raw_name.replace("\\", "/").split("/") if part]
    base_name = segments[-1] if segments else ""

    base_name = base_name.strip(" .")
    stem = TRAILING_EXTENSION_PATTERN.sub("", base_name)
    stem = ILLEGAL_FILENAME_CHARS_PATTERN.sub("-", stem)
    stem = re.sub(r"\s+", "-", stem)
    stem = re.sub(r"-{2,}", "-", stem)
    stem = stem.strip(" .-_")

    first_token = stem.split(".")[0].lower() if stem else ""
    if not stem or first_token in WINDOWS_RESERVED_NAMES:
        stem = default_stem

    if len(stem) > max_stem_length:
        stem = stem[:max_stem_length].rstrip(" .-_") or default_stem

    if suffix and not stem.lower().endswith(suffix.lower()):
        stem = f"{stem}{suffix}"

    return f"{stem}{normalized_ext}"


def build_content_disposition(filename: str) -> str:
    """Membuat header Content-Disposition aman (ASCII fallback + RFC 5987 UTF-8)."""
    ascii_fallback = (
        filename.encode("ascii", errors="ignore").decode("ascii").replace('"', "")
    )
    if not ascii_fallback or ascii_fallback.startswith("."):
        ascii_fallback = f"naskah{ascii_fallback}"
    encoded_utf8 = quote(filename, safe="")
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded_utf8}"


def export_to_docx(text: str, title: str | None = None) -> bytes:
    """Mengekspor teks hasil suntingan ke dokumen .docx baru di memori."""
    normalized = normalize_text(text)
    if not normalized.strip():
        raise EmptyInputError(
            "Naskah kosong. Tidak ada teks yang dapat diekspor ke .docx."
        )

    try:
        from docx import Document
        from docx.shared import Pt
    except ImportError as exc:
        raise FileReadError(
            "Library 'python-docx' belum terpasang. "
            "Jalankan 'pip install python-docx' di terminal."
        ) from exc

    doc = Document()
    if title and title.strip():
        doc.core_properties.title = title.strip()

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(11)
    normal_style.paragraph_format.space_after = Pt(6)
    normal_style.paragraph_format.line_spacing = 1.15

    for line in normalized.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue

        heading_match = MARKDOWN_HEADING_PATTERN.match(stripped)
        if heading_match:
            level = len(heading_match.group(1))
            heading_text = heading_match.group(2).strip()
            doc.add_heading(heading_text, level=level)
        else:
            doc.add_paragraph(stripped)

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def export_to_text_bytes(text: str) -> bytes:
    """Mengekspor teks (.txt atau .md) sebagai byte UTF-8 dengan baris baru standar."""
    normalized = normalize_text(text)
    if not normalized.strip():
        raise EmptyInputError(
            "Naskah kosong. Tidak ada teks yang dapat diekspor."
        )
    return normalized.encode("utf-8")


def _escape_inline_code(value: str) -> str:
    cleaned = value.replace("\n", " ").replace("`", "'")
    return f"`{cleaned}`"


def export_audit_report_md(
    result: DocumentAnalysisResult,
    source_filename: str | None = None,
) -> bytes:
    """Membuat laporan audit swasunting dalam format Markdown."""
    stats = result.stats
    summary = result.summary
    source_label = (
        source_filename.strip()
        if source_filename and source_filename.strip()
        else "Teks langsung"
    )

    lines: list[str] = [
        "# Laporan Audit Naskah (SuntingLokal v2.0)",
        "",
        f"- **Sumber naskah:** {source_label}",
        "",
        "## Ringkasan Statistik",
        "",
        f"- Jumlah kata: **{stats.word_count}**",
        f"- Karakter (dengan spasi): **{stats.char_count_with_spaces}**",
        f"- Karakter (tanpa spasi): **{stats.char_count_without_spaces}**",
        f"- Jumlah kalimat: **{stats.sentence_count}**",
        f"- Jumlah paragraf: **{stats.paragraph_count}**",
        f"- Rata-rata kata per kalimat: **{stats.avg_words_per_sentence:.1f}**",
        f"- Estimasi waktu baca: **{stats.reading_time_minutes:.1f} menit**",
        "",
        "## Rekap Temuan",
        "",
        f"- Total temuan: **{summary.get('total', 0)}**",
        f"- Ejaan Mekanis: **{summary.get(CATEGORY_MECHANICAL, 0)}**",
        f"- EYD: **{summary.get(CATEGORY_EYD, 0)}**",
        f"- KBBI & Kamus Pribadi: **{summary.get(CATEGORY_KBBI, 0)}**",
        f"- Gaya Bahasa: **{summary.get(CATEGORY_STYLE, 0)}**",
        f"- Siap terapkan otomatis: **{summary.get('auto_fixable', 0)}**",
        f"- Perlu tinjauan penulis: **{summary.get('review_needed', 0)}**",
        "",
        "## Daftar Temuan",
        "",
    ]

    if not result.issues:
        lines.append("Tidak ada temuan berdasarkan aturan aktif saat ini.")
    else:
        for idx, issue in enumerate(result.issues, start=1):
            cat_label = CATEGORY_LABELS.get(issue.category, issue.category)
            conf_label = (
                "Tinggi" if issue.confidence == CONFIDENCE_HIGH else "Perlu Tinjauan"
            )
            lines.append(
                f"{idx}. **[{cat_label} | {conf_label}]** "
                f"Paragraf {issue.paragraph_index} ({issue.rule_id})"
            )
            lines.append(f"   - Teks asal: {_escape_inline_code(issue.original)}")
            if issue.suggestion is not None:
                lines.append(f"   - Saran: {_escape_inline_code(issue.suggestion)}")
            lines.append(f"   - Keterangan: {issue.message}")
            lines.append(f"   - Sebelum: {issue.context_before}")
            if issue.context_after is not None:
                lines.append(f"   - Sesudah: {issue.context_after}")
            lines.append("")

    report_text = "\n".join(lines).rstrip() + "\n"
    return report_text.encode("utf-8")