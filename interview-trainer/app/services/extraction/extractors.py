"""Extractors turning uploaded files into text and images.

Images are not OCR-ed locally: they are passed to the vision model,
which reads the text and structures it in a single call.
"""

import io
from pathlib import PurePath

from docx import Document
from pypdf import PdfReader

from app.services.extraction.base import (
    ExtractedContent,
    ImagePart,
    UnsupportedFileError,
)

TEXT_EXTENSIONS = {".txt", ".md", ".rst", ".csv", ".json", ".yaml", ".yml"}
IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}
CODE_LANGUAGES = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".java": "java",
    ".kt": "kotlin",
    ".go": "go",
    ".rs": "rust",
    ".c": "c",
    ".cpp": "cpp",
    ".cs": "csharp",
    ".php": "php",
    ".rb": "ruby",
    ".swift": "swift",
    ".sql": "sql",
    ".sh": "bash",
}


def _decode(data: bytes) -> str:
    """Decode bytes as UTF-8, falling back to a lossy decode."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1251", errors="replace")


def extract_text_file(filename: str, data: bytes) -> ExtractedContent:
    """Extract content of a plain text or markdown file."""
    return ExtractedContent(filename, text=_decode(data))


def extract_code_file(filename: str, data: bytes) -> ExtractedContent:
    """Extract source code and wrap it in a fenced block."""
    language = CODE_LANGUAGES[PurePath(filename).suffix.lower()]
    body = _decode(data)
    return ExtractedContent(filename, text=f"```{language}\n{body}\n```")


def extract_pdf(filename: str, data: bytes) -> ExtractedContent:
    """Extract text from every page of a PDF file.

    Scanned PDFs without a text layer yield an empty result; rendering
    pages to images is a planned improvement.
    """
    reader = PdfReader(io.BytesIO(data))
    pages = [page.extract_text() or "" for page in reader.pages]
    return ExtractedContent(filename, text="\n\n".join(pages))


def extract_docx(filename: str, data: bytes) -> ExtractedContent:
    """Extract paragraphs and table cells from a DOCX file."""
    document = Document(io.BytesIO(data))
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return ExtractedContent(filename, text="\n".join(parts))


def extract_image(filename: str, data: bytes) -> ExtractedContent:
    """Wrap an image so it can be sent to the vision model."""
    media_type = IMAGE_TYPES[PurePath(filename).suffix.lower()]
    return ExtractedContent(filename, images=[ImagePart(media_type, data)])


def extract(filename: str, data: bytes) -> ExtractedContent:
    """Pick an extractor by file extension and run it.

    Raises:
        UnsupportedFileError: if the extension is not supported.
    """
    suffix = PurePath(filename).suffix.lower()
    if suffix in TEXT_EXTENSIONS:
        return extract_text_file(filename, data)
    if suffix in CODE_LANGUAGES:
        return extract_code_file(filename, data)
    if suffix in IMAGE_TYPES:
        return extract_image(filename, data)
    if suffix == ".pdf":
        return extract_pdf(filename, data)
    if suffix == ".docx":
        return extract_docx(filename, data)
    raise UnsupportedFileError(f"Unsupported file type: {suffix or '?'}")


def supported_extensions() -> set[str]:
    """Return all file extensions accepted by the service."""
    return (
        TEXT_EXTENSIONS
        | set(CODE_LANGUAGES)
        | set(IMAGE_TYPES)
        | {".pdf", ".docx"}
    )
