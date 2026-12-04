import json
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter

from app.services.extraction import extractors

FIXTURES = Path(__file__).parent / "fixtures"
EXPECTED = json.loads((FIXTURES / "expected.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("filename", EXPECTED)
def test_extract_fixture(filename):
    expected = EXPECTED[filename]
    data = (FIXTURES / filename).read_bytes()
    content = extractors.extract(filename, data)

    assert not content.is_empty
    offsets = [
        content.text.index(text) for text in expected.get("text_contains", [])
    ]
    assert offsets == sorted(offsets)
    assert len(content.images) == expected.get("images", 0)
    for part in content.images:
        assert part.media_type == "image/png"
        with Image.open(BytesIO(part.data)) as image:
            assert image.format == "PNG"
            image.verify()


@pytest.mark.parametrize(
    "filename",
    ("theory.txt", "first_unique.py", "joins-table.docx", "http-status.pdf"),
)
def test_text_limit_applies_to_each_text_extractor(filename, monkeypatch):
    monkeypatch.setattr(extractors, "MAX_TEXT_CHARS", 32)
    with pytest.raises(ValueError, match="text exceeds 32 characters"):
        extractors.extract(filename, (FIXTURES / filename).read_bytes())


def test_pdf_page_limit():
    writer = PdfWriter()
    for _ in range(extractors.MAX_PDF_PAGES + 1):
        writer.add_blank_page(width=612, height=792)
    output = BytesIO()
    writer.write(output)

    with pytest.raises(ValueError, match="PDF exceeds 30 pages"):
        extractors.extract("long.pdf", output.getvalue())


def test_scanned_page_limit():
    writer = PdfWriter()
    scan = PdfReader(FIXTURES / "isolation-scan.pdf").pages[0]
    for _ in range(extractors.MAX_PDF_SCAN_PAGES + 1):
        writer.add_page(scan)
    output = BytesIO()
    writer.write(output)

    with pytest.raises(ValueError, match="PDF exceeds 10 scanned pages"):
        extractors.extract("scans.pdf", output.getvalue())


def test_mixed_pdf_preserves_text_and_renders_only_the_scan():
    writer = PdfWriter()
    for filename in ("http-status.pdf", "isolation-scan.pdf"):
        writer.add_page(PdfReader(FIXTURES / filename).pages[0])
    writer.add_blank_page(width=612, height=792)
    output = BytesIO()
    writer.write(output)

    content = extractors.extract("mixed.pdf", output.getvalue())
    assert "HTTP 401 and 403" in content.text
    (scan,) = content.images
    with Image.open(BytesIO(scan.data)) as image:
        assert max(image.size) <= extractors.MAX_PDF_IMAGE_EDGE
