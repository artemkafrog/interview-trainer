import io

import pytest
from docx import Document

from app.core.filetypes import FileTypeError, detect_file_type

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 20
PDF = b"%PDF-1.7\n1 0 obj\n"


def make_docx() -> bytes:
    buffer = io.BytesIO()
    Document().save(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("name", "data", "mime"),
    [
        ("a.pdf", PDF, "application/pdf"),
        ("a.png", PNG, "image/png"),
        ("a.JPG", JPEG, "image/jpeg"),
        ("a.gif", b"GIF89a" + b"0" * 10, "image/gif"),
        ("a.webp", b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp"),
        ("a.py", b"print(1)\n", "text/plain"),
        ("a.md", "Привет".encode(), "text/plain"),
    ],
)
def test_valid_files_return_mime(name, data, mime):
    assert detect_file_type(name, data) == mime


def test_valid_docx():
    assert detect_file_type("a.docx", make_docx()).endswith("document")


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("a.pdf", b"just text"),
        ("a.png", JPEG),
        ("a.jpg", PNG),
        ("a.webp", PNG),
        ("a.docx", b"PK\x03\x04 not really a zip"),
        ("a.txt", PDF),
        ("a.py", b"abc\x00def"),
        ("a.txt", b""),
    ],
)
def test_mismatching_content_is_rejected(name, data):
    with pytest.raises(FileTypeError):
        detect_file_type(name, data)


def test_zip_without_word_parts_is_not_docx():
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("hello.txt", "hi")
    with pytest.raises(FileTypeError):
        detect_file_type("a.docx", buffer.getvalue())
