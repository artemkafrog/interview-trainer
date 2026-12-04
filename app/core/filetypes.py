"""Validation of uploaded files by content (magic bytes).

The file extension alone is attacker-controlled, so the real type is
checked against the first bytes of the data.
"""

import io
import zipfile
from pathlib import PurePath

TEXT_MIME = "text/plain"
MAX_DOCX_ENTRIES = 2_000
MAX_DOCX_UNPACKED_BYTES = 200 * 1024 * 1024

_MAGIC_BY_EXTENSION: dict[str, tuple[bytes, ...]] = {
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".gif": (b"GIF87a", b"GIF89a"),
}
_MIME_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".docx": (
        "application/vnd.openxmlformats-officedocument."
        "wordprocessingml.document"
    ),
}
# Signatures that must never appear at the start of a "text" file.
_BINARY_SIGNATURES = (
    b"%PDF-",
    b"\x89PNG",
    b"\xff\xd8\xff",
    b"GIF8",
    b"PK\x03\x04",
    b"RIFF",
    b"\x7fELF",
    b"MZ",
)


class FileTypeError(ValueError):
    """Raised when file content does not match its extension."""


def _check_pdf(data: bytes) -> None:
    """Require the ``%PDF-`` header near the start of the file."""
    if b"%PDF-" not in data[:1024]:
        raise FileTypeError("content is not a PDF")


def _check_webp(data: bytes) -> None:
    """Require a RIFF container with the WEBP form type."""
    if not (data[:4] == b"RIFF" and data[8:12] == b"WEBP"):
        raise FileTypeError("content is not a WebP image")


def _check_docx(data: bytes) -> None:
    """Require a sane ZIP archive with the mandatory Word parts."""
    if not data.startswith(b"PK\x03\x04"):
        raise FileTypeError("content is not a DOCX document")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            names = {entry.filename for entry in entries}
            unpacked = sum(entry.file_size for entry in entries)
    except zipfile.BadZipFile as exc:
        raise FileTypeError("content is not a DOCX document") from exc
    if "[Content_Types].xml" not in names or "word/document.xml" not in names:
        raise FileTypeError("content is not a DOCX document")
    if len(entries) > MAX_DOCX_ENTRIES or unpacked > MAX_DOCX_UNPACKED_BYTES:
        raise FileTypeError("document is suspiciously large when unpacked")


def _check_text(data: bytes) -> None:
    """Require text-like content: no NUL bytes, no binary signature."""
    if data.startswith(_BINARY_SIGNATURES) or b"\x00" in data[:8192]:
        raise FileTypeError("content is binary, expected text")


def detect_file_type(filename: str, data: bytes) -> str:
    """Validate ``data`` against the extension and return its MIME type.

    Args:
        filename: Original file name; only the extension is used.
        data: Full file content.

    Returns:
        The MIME type derived from the verified content.

    Raises:
        FileTypeError: If the content does not match the extension.
    """
    if not data:
        raise FileTypeError("file is empty")
    suffix = PurePath(filename).suffix.lower()
    if suffix == ".pdf":
        _check_pdf(data)
    elif suffix == ".webp":
        _check_webp(data)
    elif suffix == ".docx":
        _check_docx(data)
    elif suffix in _MAGIC_BY_EXTENSION:
        if not data.startswith(_MAGIC_BY_EXTENSION[suffix]):
            raise FileTypeError("content does not match the extension")
    else:
        _check_text(data)
    return _MIME_BY_EXTENSION.get(suffix, TEXT_MIME)
