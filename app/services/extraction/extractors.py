"""Extractors turning uploaded files into text and images.

Images are not OCR-ed locally: they are passed to the vision model,
which reads the text and structures it in a single call.
"""

import io
from contextlib import closing
from pathlib import PurePath
from threading import Lock

import pypdfium2
from docx import Document
from docx.table import Table
from pypdf import PdfReader

from app.services.extraction.base import (
    ExtractedContent,
    ImagePart,
    UnsupportedFileError,
)

MAX_TEXT_CHARS = 60_000
MAX_PDF_PAGES = 30
MAX_PDF_SCAN_PAGES = 10
MIN_PDF_TEXT_CHARS = 20
MAX_PDF_IMAGE_EDGE = 1280
PDF_RENDER_LOCK = Lock()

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


def _check_text_length(filename: str, length: int) -> None:
    """Reject extracted text that exceeds the per-file limit."""
    if length > MAX_TEXT_CHARS:
        raise ValueError(
            f"{filename}: text exceeds {MAX_TEXT_CHARS} characters"
        )


def extract_text_file(filename: str, data: bytes) -> ExtractedContent:
    """Extract content of a plain text or markdown file."""
    text = _decode(data)
    _check_text_length(filename, len(text))
    return ExtractedContent(filename, text=text)


def extract_code_file(filename: str, data: bytes) -> ExtractedContent:
    """Extract source code and wrap it in a fenced block."""
    language = CODE_LANGUAGES[PurePath(filename).suffix.lower()]
    text = f"```{language}\n{_decode(data)}\n```"
    _check_text_length(filename, len(text))
    return ExtractedContent(filename, text=text)


def _render_pdf_pages(data: bytes, indices: list[int]) -> list[ImagePart]:
    """Render selected pages as bounded PNGs for the vision model."""
    images = []
    # PDFium cannot run concurrently in threads, even for different documents.
    with PDF_RENDER_LOCK, closing(pypdfium2.PdfDocument(data)) as document:
        for index in indices:
            with closing(document[index]) as page:
                scale = min(2, MAX_PDF_IMAGE_EDGE / max(page.get_size()))
                with closing(page.render(scale=scale)) as bitmap:
                    with bitmap.to_pil() as image, io.BytesIO() as output:
                        image.save(output, format="PNG")
                        images.append(
                            ImagePart("image/png", output.getvalue())
                        )
    return images


def extract_pdf(filename: str, data: bytes) -> ExtractedContent:
    """Extract text and render pages that consist primarily of images."""
    reader = PdfReader(io.BytesIO(data))
    if len(reader.pages) > MAX_PDF_PAGES:
        raise ValueError(f"{filename}: PDF exceeds {MAX_PDF_PAGES} pages")

    pages = []
    scanned_pages = []
    text_length = 0
    for index, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        text_length += len(text) + (2 if index else 0)
        _check_text_length(filename, text_length)
        pages.append(text)
        if len(text.strip()) < MIN_PDF_TEXT_CHARS and len(page.images):
            scanned_pages.append(index)
    if len(scanned_pages) > MAX_PDF_SCAN_PAGES:
        raise ValueError(
            f"{filename}: PDF exceeds {MAX_PDF_SCAN_PAGES} scanned pages"
        )
    images = _render_pdf_pages(data, scanned_pages) if scanned_pages else []
    return ExtractedContent(filename, text="\n\n".join(pages), images=images)


def extract_docx(filename: str, data: bytes) -> ExtractedContent:
    """Extract paragraphs and table cells in document order."""
    document = Document(io.BytesIO(data))
    parts = []
    for block in document.iter_inner_content():
        if isinstance(block, Table):
            parts.extend(
                " | ".join(cell.text for cell in row.cells)
                for row in block.rows
            )
        elif block.text.strip():
            parts.append(block.text)
    text = "\n".join(parts)
    _check_text_length(filename, len(text))
    return ExtractedContent(filename, text=text)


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
